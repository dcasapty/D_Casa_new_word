"""Piloto de la API oficial de Meta con plantillas (2026-12-11): el catálogo, quién puede recibirlas, el freno de
dinero, lo
que sale hacia el Worker y la medición por plantilla. NINGUNA prueba le habla a Meta ni al Worker de verdad:
``requests`` es un
doble (ver ``JuanCase``)."""
from datetime import timedelta
from unittest.mock import patch

from psycopg2 import IntegrityError

from odoo import Command, fields
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import tagged
from odoo.tools import mute_logger

from ..models import mensaje as M
from ..models import plantilla_meta as P
from .common import JuanCase, respuesta_http

NOMBRE_SEED = 'seguimiento_interes'


@tagged('post_install', '-at_install')
class TestLoPuroDeLasPlantillas(JuanCase):
    """Las cuentas sin base de datos: huecos, textos y nombres."""

    def test_los_huecos_en_orden_de_aparicion(self):
        self.assertEqual(P.huecos_del_texto('Hola {{1}}, soy {{2}}. {{1}}'), [1, 2, 1])
        self.assertEqual(P.problema_de_huecos('Hola {{1}}, soy {{2}} de {{3}}'), '')
        self.assertEqual(P.problema_de_huecos('Sin variables'), '')

    def test_huecos_salteados_o_desordenados_no_pasan(self):
        for texto in ('Hola {{2}}', 'Hola {{1}} y {{3}}', 'Hola {{2}}, soy {{1}}', 'Hola {{0}}'):
            self.assertTrue(P.problema_de_huecos(texto), texto)

    def test_no_mas_de_diez_variables(self):
        texto = ' '.join(f'{{{{{n}}}}}' for n in range(1, P.MAX_VARIABLES + 2))
        self.assertTrue(P.problema_de_huecos(texto))

    def test_armar_el_texto(self):
        self.assertEqual(P.armar_texto('Hola {{1}}, soy {{2}} de D\'CASA.', ['Karen', 'Hillary']),
                         'Hola Karen, soy Hillary de D\'CASA.')
        # Un hueco sin valor se deja como está (nunca revienta).
        self.assertEqual(P.armar_texto('Hola {{1}} {{2}}', ['Karen']), 'Hola Karen {{2}}')

    def test_limpiar_un_valor(self):
        self.assertEqual(P.limpiar_valor('  Cama \n King\t Roma  '), 'Cama King Roma')
        self.assertEqual(len(P.limpiar_valor('x' * 500)), P.MAX_LARGO_VARIABLE)
        self.assertEqual(P.limpiar_valor(None), '')

    def test_nombre_de_pila(self):
        self.assertEqual(P.nombre_de_pila('Hillary-Hark'), 'Hillary')
        self.assertEqual(P.nombre_de_pila('Vendedora Prueba'), 'Vendedora')
        self.assertEqual(P.nombre_de_pila('KAREN PÉREZ'), 'Karen')
        self.assertEqual(P.nombre_de_pila('María del Carmen'), 'María')
        self.assertEqual(P.nombre_de_pila(''), '')
        self.assertEqual(P.nombre_de_pila(None), '')

    def test_claves_de_variables(self):
        self.assertEqual(P.claves_de_variables(' Nombre, firma ,producto,, '), ['nombre', 'firma', 'producto'])
        self.assertEqual(P.claves_de_variables(False), [])


@tagged('post_install', '-at_install')
class TestCatalogoDePlantillas(JuanCase):

    def nueva(self, **valores):
        return self.env['dcasa.plantilla.meta'].create({
            'name': 'prueba_uno', 'texto': 'Hola {{1}}, ¿sigues buscando {{2}}?', 'variables': 'nombre, producto',
            **valores})

    def test_viene_apagado_y_con_las_cifras_de_la_duena(self):
        valores = self.env['dcasa.juan.ajustes'].default_get([
            'plantillas_oficiales_activas', 'plantillas_precio_usd', 'plantillas_tope_mensual_usd',
            'plantillas_ventas_minimas'])
        self.assertFalse(valores['plantillas_oficiales_activas'], 'apagado de fábrica')
        self.assertEqual(valores['plantillas_tope_mensual_usd'], 3000.0)   # decisión del dueño, 2026-12-20
        self.assertEqual(valores['plantillas_ventas_minimas'], 3)
        self.assertEqual(valores['plantillas_precio_usd'], 0.13, 'el estimado, editable (lo que facturó Meta)')

    def test_el_ajuste_del_20dic_solo_cambia_los_valores_viejos_de_fabrica(self):
        ajustes = self.env['dcasa.juan.ajustes'].obtener()
        ajustes.write({'plantillas_precio_usd': 0.085, 'plantillas_tope_mensual_usd': 75.0})
        self.env['dcasa.juan.ajustes']._dcasa_precio_y_tope_20dic()
        self.assertEqual((ajustes.plantillas_precio_usd, ajustes.plantillas_tope_mensual_usd), (0.13, 3000.0))
        ajustes.write({'plantillas_precio_usd': 0.2, 'plantillas_tope_mensual_usd': 500.0})
        self.env['dcasa.juan.ajustes']._dcasa_precio_y_tope_20dic()
        self.assertEqual((ajustes.plantillas_precio_usd, ajustes.plantillas_tope_mensual_usd), (0.2, 500.0),
                         'lo que Gerencia cambió a mano no se toca')

    def test_el_gasto_del_mes_no_es_una_columna_guardada(self):
        campos = self.env['dcasa.juan.ajustes']._fields
        for nombre in ('plantillas_enviadas_mes', 'plantillas_gasto_mes_usd', 'plantillas_pausadas_por_tope',
                       'plantillas_ventas_mes'):
            self.assertFalse(campos[nombre].store, f'{nombre} se calcula, no se guarda')
        # Y los números de cada plantilla tampoco.
        for nombre in ('enviadas_mes', 'respondieron_mes', 'ventas_mes', 'enviadas_total', 'respondieron_total',
                       'ventas_total'):
            self.assertFalse(self.env['dcasa.plantilla.meta']._fields[nombre].store)

    def test_las_dos_plantillas_de_la_duena_vienen_pendientes_y_sin_precio(self):
        Plantilla = self.env['dcasa.plantilla.meta']
        interes = self.env.ref('dcasa_conversaciones.plantilla_meta_seguimiento_interes')
        cotizacion = self.env.ref('dcasa_conversaciones.plantilla_meta_cotizacion_vigente')
        self.assertEqual(Plantilla.search_count([('estado', '=', 'aprobada')]), 0,
                         'ninguna sale hasta que Meta apruebe')
        self.assertEqual((interes.estado, cotizacion.estado), ('pendiente', 'pendiente'))
        self.assertEqual(cotizacion.texto,
                         'Hola {{1}}, tu cotización de {{2}} sigue disponible. ¿Te ayudo a cerrarla hoy?')
        self.assertIn('Vi que te interesó {{3}}', interes.texto)
        self.assertEqual(P.claves_de_variables(interes.variables), ['nombre', 'firma', 'producto'])
        for plantilla in (interes, cotizacion):
            self.assertFalse(P.RE_DINERO.search(plantilla.texto), 'el precio va en la respuesta, no en la plantilla')
            self.assertEqual(plantilla.categoria, 'marketing')
        # Quien firma ya no es un nombre fijo: es una variable.
        self.assertNotIn('Hillary', interes.texto)

    def test_el_nombre_en_meta_y_el_idioma_se_validan(self):
        for malo in ('Con Espacios', 'mayúsculas', 'con-guion', '', 'x' * 513):
            with self.assertRaises(ValidationError, msg=malo), self.cr.savepoint():
                self.nueva(name=malo)
        for malo in ('español', 'ES', 'e', 'es_pa'):
            with self.assertRaises(ValidationError, msg=malo), self.cr.savepoint():
                self.nueva(idioma=malo)
        self.assertTrue(self.nueva(idioma='es_PA').exists())

    def test_las_variables_tienen_que_cuadrar_con_el_texto(self):
        with self.assertRaises(ValidationError), self.cr.savepoint():
            self.nueva(variables='nombre')   # el texto tiene dos
        with self.assertRaises(ValidationError), self.cr.savepoint():
            self.nueva(variables='nombre, color')   # «color» no existe
        with self.assertRaises(ValidationError), self.cr.savepoint():
            self.nueva(texto='Hola {{2}}', variables='nombre')   # huecos salteados
        self.assertTrue(self.nueva(texto='Hola, ¿sigues buscando una cama?', variables='').exists(), 'sin variables')

    def test_la_plantilla_no_lleva_precios(self):
        with self.assertRaises(ValidationError):
            self.nueva(texto='Hola {{1}}, tu {{2}} cuesta $100', variables='nombre, producto')

    def test_mismo_nombre_e_idioma_una_sola_vez(self):
        self.nueva()
        with self.assertRaises(IntegrityError), mute_logger('odoo.sql_db'), self.cr.savepoint():
            self.nueva()
        self.assertTrue(self.nueva(idioma='en_US').exists(), 'en otro idioma sí')

    def test_el_texto_de_muestra_usa_los_ejemplos(self):
        plantilla = self.nueva(ejemplos='Karen\nCama King Roma')
        self.assertEqual(plantilla.texto_de_muestra, 'Hola Karen, ¿sigues buscando Cama King Roma?')
        self.assertEqual(plantilla.n_variables, 2)

    def test_solo_gerencia_ve_y_cambia_las_plantillas(self):
        Plantilla = self.env['dcasa.plantilla.meta']
        self.assertTrue(Plantilla.with_user(self.gerente).search([]))
        plantilla = Plantilla.with_user(self.gerente).create({'name': 'de_gerencia', 'texto': 'Hola', 'variables': ''})
        plantilla.write({'estado': 'aprobada'})
        for usuario in (self.vendedora, self.interno, self.portal):
            with self.assertRaises(AccessError, msg=usuario.login):
                Plantilla.with_user(usuario).search([])
        with self.assertRaises(AccessError):
            plantilla.with_user(self.gerente).unlink()   # se archivan, no se borran


class PlantillasCase(JuanCase):
    """Una conversación del WhatsApp oficial cuyo cliente escribió hace 30 horas, el piloto encendido y un Worker
    falso."""

    def setUp(self):
        super().setUp()
        self.ajustes.write({'plantillas_oficiales_activas': True, 'canal_whatsapp_cloud': True})
        self.worker = self.configurar_worker()
        self.plantilla = self.env.ref('dcasa_conversaciones.plantilla_meta_seguimiento_interes')
        self.plantilla.estado = 'aprobada'
        self.conv = self.chat('50760001111', 'KAREN PÉREZ')

    def chat(self, id_externo, nombre='CLIENTE PRUEBA', horas=30, canal='whatsapp_cloud'):
        """Una conversación cuyo cliente escribió por última vez hace ``horas`` horas, con su ficha."""
        conv = self.conversacion('Hola, busco una cama', canal=canal, id_externo=id_externo,
                                 ts=fields.Datetime.now() - timedelta(hours=horas))
        conv.partner_id = self.Partner.create({'name': nombre})   # una ficha propia: su nombre es el de la prueba
        return conv

    def respuesta_del_worker(self, id_canal='wamid.plantilla.1', estado=200, **extra):
        cuerpo = {'ok': True, 'id_mensaje': id_canal, **extra}
        self.worker.return_value = respuesta_http(cuerpo, estado)

    def enviar(self, conv=None, producto='Cama King Roma', usuario=None, **datos):
        return self.plantilla._enviar_a(
            conv or self.conv, {'producto': producto, **datos}, usuario=usuario or self.vendedora)

    def llamadas_a_plantilla(self):
        return [c for c in self.worker.call_args_list if c.args[1].endswith('/odoo/plantilla')]


@tagged('post_install', '-at_install')
class TestEnviarUnaPlantilla(PlantillasCase):

    def test_sale_por_su_ruta_con_nombre_idioma_y_variables_en_orden(self):
        self.respuesta_del_worker('wamid.p1', partes=[{'id_canal': 'wamid.p1', 'tipo': 'texto'}])
        mensaje = self.enviar()
        llamada = self.llamadas_a_plantilla()[0]
        self.assertEqual(llamada.args, ('POST', 'https://juan.prueba.example.com/odoo/plantilla'))
        cuerpo = llamada.kwargs['json']
        self.assertEqual(cuerpo['canal'], 'whatsapp_cloud')
        self.assertEqual(cuerpo['id_externo'], '50760001111')
        self.assertEqual(cuerpo['plantilla'], {
            'nombre': NOMBRE_SEED, 'idioma': 'es', 'variables': ['Karen', 'Vendedora', 'Cama King Roma']})
        self.assertTrue(cuerpo['id_envio'].startswith('odoo-'), 'la llave contra duplicados')
        self.assertEqual(cuerpo['texto'], "Hola Karen, soy Vendedora de D'CASA. Vi que te interesó Cama King Roma. "
                                          "¿Sigues buscándolo? Tengo una oferta vigente para ti.")
        # Una sola llamada, y no por /odoo/enviar (el texto libre no sale fuera de la ventana).
        self.assertEqual(len(self.worker.call_args_list), 1)
        self.assertEqual(mensaje.estado_envio, 'enviado')
        self.assertEqual(mensaje.id_mensaje, 'wamid.p1', 'se queda con el id que dio Meta (para las palomitas)')
        self.assertEqual(mensaje.plantilla_id, self.plantilla)
        self.assertEqual(mensaje.plantilla_variables, ['Karen', 'Vendedora', 'Cama King Roma'])
        self.assertEqual(mensaje.parte_ids.mapped('id_canal'), ['wamid.p1'])

    def test_el_chat_muestra_lo_que_leyo_el_cliente_y_deja_un_aviso(self):
        mensaje = self.enviar()
        self.assertIn("Vi que te interesó Cama King Roma", mensaje.texto)
        self.assertEqual((mensaje.direccion, mensaje.autor, mensaje.tipo), ('saliente', 'vendedora', 'mensaje'))
        self.assertEqual(mensaje.usuario_id, self.vendedora)
        avisos = self.conv.mensaje_ids.filtered(lambda m: m.tipo == 'aviso')
        self.assertTrue(any(NOMBRE_SEED in (a.texto or '') for a in avisos))
        self.assertEqual(self.conv.ultimo_mensaje_autor, 'vendedora')

    def test_no_toma_la_conversacion_ni_calla_a_juan(self):
        self.assertEqual(self.conv.estado, 'bot')
        self.enviar()
        self.assertEqual(self.conv.estado, 'bot', 'cuando el cliente conteste, Juan responde')
        self.assertFalse(self.conv.asignada_a)
        self.assertFalse(self.conv.pausada_hasta)

    def test_la_firma_es_quien_escribe_o_la_que_se_pida(self):
        mensaje = self.enviar(usuario=self.gerente)
        self.assertEqual(mensaje.plantilla_variables[1], 'Gerente')
        otro = self.chat('50760002222')
        mensaje = self.enviar(otro, firma='Hillary')
        self.assertEqual(mensaje.plantilla_variables[1], 'Hillary')

    def test_el_nombre_sale_de_la_ficha_o_se_pide(self):
        mensaje = self.enviar()
        self.assertEqual(mensaje.plantilla_variables[0], 'Karen')
        otro = self.chat('50760002222', nombre='LUIS')
        self.assertEqual(self.enviar(otro, nombre='Luisito').plantilla_variables[0], 'Luisito')
        sin_ficha = self.chat('50760003333')
        sin_ficha.partner_id = False
        with self.assertRaisesRegex(UserError, 'Falta «nombre»'):
            self.enviar(sin_ficha)

    def test_los_valores_de_las_variables(self):
        for malo in ('', '   ', 'Cama a $100', 'por 50 USD', 'cuesta 10 dólares'):
            with self.assertRaises(UserError, msg=malo), self.cr.savepoint():
                self.enviar(producto=malo)
        # Saltos de línea y espacios de más se arreglan; no impiden el mensaje.
        mensaje = self.enviar(producto='Cama\nKing   Roma')
        self.assertEqual(mensaje.plantilla_variables[2], 'Cama King Roma')

    def test_un_envio_rechazado_para_siempre_queda_fallido_y_no_se_reintenta(self):
        self.respuesta_del_worker(
            estado=422, ok=False, error='whatsapp cloud 400: Template does not exist (código 132001)')
        mensaje = self.enviar()
        self.assertEqual(mensaje.estado_envio, 'fallido')
        self.assertIn('132001', mensaje.error_envio)
        self.assertFalse(mensaje.envio_incierto, 'el Worker dijo con claridad que no salió')
        self.Mensaje._cron_reintentar_envios()
        self.assertEqual(len(self.llamadas_a_plantilla()), 1, 'no se reintenta')

    def test_un_fallo_del_momento_se_reintenta_con_la_misma_llave_y_se_cobra_una_vez(self):
        self.respuesta_del_worker(estado=502, ok=False, error='whatsapp cloud 500: caído')
        mensaje = self.enviar()
        self.assertEqual(mensaje.estado_envio, 'por_enviar')
        self.assertTrue(mensaje.envio_incierto, 'pudo haber salido: se dice')
        primera_llave = self.llamadas_a_plantilla()[0].kwargs['json']['id_envio']
        # El Worker vuelve y el cron lo reintenta con la misma llave.
        self.respuesta_del_worker('wamid.p2')
        mensaje.with_context(**{M.CLAVE_SISTEMA: True}).write({
            'ultimo_intento': fields.Datetime.now() - timedelta(minutes=5)})
        self.Mensaje._cron_reintentar_envios()
        llamadas = self.llamadas_a_plantilla()
        self.assertEqual(len(llamadas), 2)
        self.assertEqual(llamadas[1].kwargs['json']['id_envio'], primera_llave)
        self.assertEqual(mensaje.estado_envio, 'enviado')
        self.assertEqual(self.ajustes._plantillas_enviadas_del_mes(), 1, 'un mensaje, un cobro')

    def test_un_problema_de_la_cuenta_de_meta_avisa_a_gerencia_como_siempre(self):
        self.respuesta_del_worker(estado=502, ok=False, error='whatsapp cloud 400: pago (código 131042)')
        with patch.object(self.env.registry['dcasa.mensaje'], '_avisar_problema_de_cuenta', autospec=True) as aviso:
            self.enviar()
        aviso.assert_called_once()
        self.assertEqual(aviso.call_args.args[1], {131042})

    def test_un_mensaje_normal_sigue_saliendo_por_su_ruta(self):
        """El cambio de ``_enviar`` no toca lo de siempre."""
        self.respuesta_del_worker('wamid.normal')
        conv = self.chat('50760004444', horas=1)
        mensaje = conv._crear_mensaje_de_odoo('Hola, te escribo yo', usuario=self.vendedora)
        mensaje._enviar()
        llamada = self.worker.call_args
        self.assertTrue(llamada.args[1].endswith('/odoo/enviar'))
        self.assertEqual(llamada.kwargs['json']['texto'], 'Hola, te escribo yo')
        self.assertNotIn('plantilla', llamada.kwargs['json'])
        self.assertFalse(mensaje.plantilla_id)


@tagged('post_install', '-at_install')
class TestApagadoDeFabricaYFrenos(PlantillasCase):

    def sin_llamadas(self):
        self.assertEqual(self.worker.call_args_list, [], 'no se le habló al Worker')
        self.assertFalse(self.env['dcasa.mensaje'].search([('plantilla_id', '!=', False)]), 'no quedó ningún mensaje')

    def test_apagado_no_sale_nada(self):
        self.ajustes.plantillas_oficiales_activas = False
        with self.assertRaisesRegex(UserError, 'apagadas'):
            self.enviar()
        self.sin_llamadas()

    def test_el_whatsapp_oficial_apagado_tampoco(self):
        self.ajustes.canal_whatsapp_cloud = False
        with self.assertRaisesRegex(UserError, 'WhatsApp oficial está apagado'):
            self.enviar()
        self.sin_llamadas()

    def test_sin_worker_configurado_no_se_deja_nada_a_medias(self):
        with patch.dict('os.environ', {'JUAN_URL': '', 'JUAN_WORKER_TOKEN': ''}):
            with self.assertRaisesRegex(UserError, 'Worker'):
                self.enviar()
        self.sin_llamadas()

    def test_solo_sale_una_plantilla_aprobada_y_activa(self):
        for estado in ('pendiente', 'pausada'):
            self.plantilla.estado = estado
            with self.assertRaisesRegex(UserError, 'no sale'):
                self.enviar()
        self.plantilla.write({'estado': 'aprobada', 'active': False})
        with self.assertRaisesRegex(UserError, 'archivada'):
            self.enviar()
        self.sin_llamadas()

    def test_una_plantilla_a_la_vez_hasta_que_el_cliente_conteste(self):
        mensaje = self.enviar()
        with self.assertRaisesRegex(UserError, 'Ya se le mandó una plantilla'):
            self.enviar()
        self.assertEqual(len(self.llamadas_a_plantilla()), 1)
        # El cliente contesta («sí, dime») y pasan otras 24 horas sin que escriba: se le puede volver a escribir.
        mensaje.with_context(**{M.CLAVE_SISTEMA: True}).write({'ts': fields.Datetime.now() - timedelta(hours=60)})
        self.registrar('sí, dime', canal='whatsapp_cloud', id_externo='50760001111',
                       ts=fields.Datetime.now() - timedelta(hours=25))
        self.conv.invalidate_recordset()
        self.assertEqual(self.env['dcasa.plantilla.meta']._motivo_de_la_conversacion(self.conv), '')


@tagged('post_install', '-at_install')
class TestQuienPuedeRecibirla(PlantillasCase):

    def motivo(self, conv=None, **kw):
        return self.env['dcasa.plantilla.meta']._motivo_de_la_conversacion(conv or self.conv, **kw)

    def test_pasadas_24_horas_y_sin_baja_si(self):
        self.assertEqual(self.motivo(), '')

    def test_dentro_de_las_24_horas_se_escribe_con_texto_normal(self):
        reciente = self.chat('50760005555', horas=23)
        self.assertIn('menos de 24 horas', self.motivo(reciente))
        with self.assertRaises(UserError):
            self.enviar(reciente)
        justo = self.chat('50760005556', horas=24.5)
        self.assertEqual(self.motivo(justo), '')

    def test_quien_nunca_escribio_no(self):
        conv = self.chat('50760006666')
        conv.ultimo_mensaje_cliente = False
        self.assertIn('nunca le escribió', self.motivo(conv))

    def test_solo_el_whatsapp_oficial(self):
        for n, canal in enumerate(('whatsapp_qr', 'telegram', 'messenger', 'instagram')):
            conv = self.chat(f'5076000{n}001', canal=canal)
            self.assertIn('solo salen por el WhatsApp oficial', self.motivo(conv), canal)
            with self.assertRaises(UserError):
                self.enviar(conv)
        self.assertEqual(len(self.worker.call_args_list), 0)

    def test_no_contactar_no(self):
        self.conv.partner_id.dcasa_no_contactar = True
        self.assertIn('pidió que no le escribamos', self.motivo())
        with self.assertRaises(UserError):
            self.enviar()
        self.assertEqual(len(self.worker.call_args_list), 0)

    def test_quien_ya_compro_no(self):
        with patch.object(type(self.conv.partner_id), '_dcasa_conv_ya_compro', lambda partner, desde=None: True):
            self.assertIn('ya es cliente', self.motivo())
            with self.assertRaises(UserError):
                self.enviar()
        self.assertEqual(len(self.worker.call_args_list), 0)
        self.assertEqual(self.motivo(), '', 'sin la compra, sí')

    def test_los_elegibles_son_los_que_cumplen_todo(self):
        Plantilla = self.env['dcasa.plantilla.meta']
        reciente = self.chat('50760005555', horas=2)
        con_baja = self.chat('50760007777')
        con_baja.partner_id.dcasa_no_contactar = True
        por_qr = self.chat('50760008888', canal='whatsapp_qr')
        ya_con_plantilla = self.chat('50760009999')
        self.enviar(ya_con_plantilla)
        elegibles = Plantilla._conversaciones_elegibles()
        self.assertIn(self.conv, elegibles)
        for fuera in (reciente, con_baja, por_qr, ya_con_plantilla):
            self.assertNotIn(fuera, elegibles, fuera.id_externo)


@tagged('post_install', '-at_install')
class TestFrenoDeDinero(PlantillasCase):

    def setUp(self):
        super().setUp()
        self.ajustes.write({'plantillas_precio_usd': 10.0, 'plantillas_tope_mensual_usd': 25.0})
        self.destinatarios = [self.chat(f'5076001000{n}') for n in range(1, 5)]

    def avisos(self):
        return patch.object(self.env.registry['dcasa.juan.ajustes'], '_avisar_al_equipo', autospec=True, return_value=1)

    def test_el_gasto_se_calcula_de_lo_enviado(self):
        self.assertEqual(self.ajustes._plantillas_enviadas_del_mes(), 0)
        with self.avisos():
            self.enviar(self.destinatarios[0])
            self.enviar(self.destinatarios[1])
        self.ajustes.invalidate_recordset()
        self.assertEqual(self.ajustes._plantillas_enviadas_del_mes(), 2)
        self.assertEqual(self.ajustes._plantillas_gasto_del_mes(), 20.0)
        self.assertEqual((self.ajustes.plantillas_enviadas_mes, self.ajustes.plantillas_gasto_mes_usd), (2, 20.0))

    def test_al_llegar_al_tope_no_sale_nada_mas_y_se_avisa_una_sola_vez(self):
        with self.avisos() as aviso:
            self.enviar(self.destinatarios[0])
            self.assertFalse(self.ajustes.plantillas_pausadas_por_tope)
            self.enviar(self.destinatarios[1])   # van 20; otra costaría 30 > 25: ya no cabe
            aviso.assert_called_once()
            self.assertEqual(self.ajustes.plantillas_aviso_tope_mes, self.ajustes._plantillas_el_mes()[2])
            with self.assertRaisesRegex(UserError, 'Se llegó al tope'):
                self.enviar(self.destinatarios[2])
            # Nada más salió, y el aviso no se repite (ni siquiera si alguien lo pide otra vez).
            self.assertEqual(len(self.llamadas_a_plantilla()), 2)
            self.assertFalse(self.ajustes._plantillas_avisar_si_llego_al_tope())
            aviso.assert_called_once()
        self.ajustes.invalidate_recordset()
        self.assertTrue(self.ajustes.plantillas_pausadas_por_tope)

    def test_el_aviso_va_a_gerencia_y_a_la_zona_con_lo_que_va_gastado(self):
        with self.avisos() as aviso:
            self.enviar(self.destinatarios[0])
            self.enviar(self.destinatarios[1])
        texto = aviso.call_args.args[1]
        self.assertIn('tope del mes', texto)
        self.assertIn('estimado', texto)
        self.assertIn('20.00', texto)
        self.assertIn('25.00', texto)
        self.assertTrue(aviso.call_args.kwargs['tarea'], 'quien no tiene Telegram recibe una tarea')

    def test_el_tope_exacto_cabe(self):
        self.ajustes.plantillas_precio_usd = 12.5
        with self.avisos():
            self.enviar(self.destinatarios[0])
            self.enviar(self.destinatarios[1])   # 25.00 = el tope: cabe
            with self.assertRaises(UserError):
                self.enviar(self.destinatarios[2])
        self.assertEqual(len(self.llamadas_a_plantilla()), 2)

    def test_al_mes_siguiente_se_reanuda_solo(self):
        with self.avisos():
            self.enviar(self.destinatarios[0])
            self.enviar(self.destinatarios[1])
        ahora = fields.Datetime.now()
        # El mes de Panamá siguiente (un mes y un día después de hoy cae siempre en el mes que sigue).
        proximo = ahora + timedelta(days=32)
        self.assertEqual(self.ajustes._plantillas_enviadas_del_mes(proximo), 0)
        self.assertEqual(self.ajustes._plantillas_motivo_del_tope(proximo), '')
        self.assertNotEqual(self.ajustes._plantillas_el_mes(proximo)[2], self.ajustes._plantillas_el_mes(ahora)[2])

    def test_lo_que_no_salio_no_cuenta(self):
        # Un rechazo definitivo: el mensaje queda fallido y no gasta.
        self.respuesta_del_worker(estado=422, ok=False, error='Template does not exist (código 132001)')
        self.enviar(self.destinatarios[0])
        self.assertEqual(self.ajustes._plantillas_enviadas_del_mes(), 0)
        # Un mensaje normal (sin plantilla) tampoco.
        self.respuesta_del_worker()
        conv = self.chat('50760011111', horas=1)
        conv._crear_mensaje_de_odoo('Hola', usuario=self.vendedora)._enviar()
        self.assertEqual(self.ajustes._plantillas_enviadas_del_mes(), 0)
        # Y uno que Meta dijo que no llegó, tampoco.
        self.respuesta_del_worker('wamid.no.llego')
        mensaje = self.enviar(self.destinatarios[1])
        self.assertEqual(self.ajustes._plantillas_enviadas_del_mes(), 1)
        mensaje.with_context(**{M.CLAVE_SISTEMA: True}).write({'estado_canal': 'fallido'})
        self.assertEqual(self.ajustes._plantillas_enviadas_del_mes(), 0)

    def test_tope_en_cero_no_deja_salir_ninguna(self):
        self.ajustes.plantillas_tope_mensual_usd = 0
        with self.assertRaisesRegex(UserError, 'tope'):
            self.enviar(self.destinatarios[0])
        self.assertEqual(self.worker.call_args_list, [])

    def test_los_ajustes_no_aceptan_negativos(self):
        for campo in ('plantillas_precio_usd', 'plantillas_tope_mensual_usd', 'plantillas_ventas_minimas'):
            with self.assertRaises(ValidationError, msg=campo), self.cr.savepoint():
                self.ajustes.write({campo: -1})

    def test_un_aviso_que_falla_no_frena_el_envio(self):
        with patch.object(self.env.registry['dcasa.juan.ajustes'], '_avisar_al_equipo', autospec=True,
                          side_effect=RuntimeError('Telegram se cayó')), \
                mute_logger('odoo.addons.dcasa_conversaciones.models.ajustes_plantillas'):
            self.enviar(self.destinatarios[0])
            mensaje = self.enviar(self.destinatarios[1])   # llega al tope y el aviso revienta
        self.assertEqual(mensaje.estado_envio, 'enviado', 'el mensaje salió igual')
        self.assertFalse(self.ajustes.plantillas_aviso_tope_mes, 'sin aviso no queda anotado: se intenta de nuevo')


@tagged('post_install', '-at_install')
class TestMedicionPorPlantilla(PlantillasCase):

    def setUp(self):
        super().setUp()
        self.cotizacion = self.env.ref('dcasa_conversaciones.plantilla_meta_cotizacion_vigente')
        self.cotizacion.estado = 'aprobada'
        self.ahora = fields.Datetime.now()
        self.envio = self.ahora - timedelta(days=60)

    def mandada(self, conv, plantilla=None, ts=None):
        """Un mensaje de plantilla que SÍ salió, a esa hora."""
        mensaje, _creado = self.Mensaje._crear_si_no_existe({
            'conversacion_id': conv.id, 'id_mensaje': self.Mensaje._id_local(), 'direccion': 'saliente',
            'autor': 'vendedora', 'texto': 'Hola', 'ts': ts or self.envio, 'origen': 'odoo',
            'usuario_id': self.vendedora.id, 'estado_envio': 'enviado',
            'plantilla_id': (plantilla or self.plantilla).id, 'plantilla_variables': ['x']})
        return mensaje

    def escribe(self, conv, ts):
        self.registrar('sí, me interesa', canal='whatsapp_cloud', id_externo=conv.id_externo, ts=ts)

    def factura(self, conv, dia, pagar=True, precio=100.0):
        factura = self.env['account.move'].create({
            'move_type': 'out_invoice', 'partner_id': conv.partner_id.id, 'invoice_date': dia,
            'invoice_line_ids': [Command.create({'name': 'Cama', 'quantity': 1, 'price_unit': precio,
                                                 'tax_ids': [Command.clear()]})]})
        factura.action_post()
        if pagar:
            self.env['account.payment.register'].with_context(
                active_model='account.move', active_ids=factura.ids).create({'payment_date': dia})._create_payments()
        return factura

    def medir(self, **kw):
        return self.env['dcasa.plantilla.meta']._medir(self.plantilla | self.cotizacion, **kw)

    def test_enviadas_respondieron_y_ventas(self):
        a = self.chat('50760021111', 'ANA')
        b = self.chat('50760022222', 'BETO')
        c = self.chat('50760023333', 'CARLA')
        d = self.chat('50760024444', 'DIEGO')
        for conv in (a, b, c, d):
            self.mandada(conv)
        self.escribe(a, self.envio + timedelta(hours=3))      # respondió dentro de las 24 horas
        self.escribe(b, self.envio + timedelta(hours=26))     # a las 26 horas: ya no cuenta como respuesta
        hecho = (self.envio + timedelta(days=12)).date()
        self.factura(a, hecho)                                # pagada 12 días después: venta
        self.factura(c, (self.envio + timedelta(days=45)).date())   # a los 45 días: no es de la plantilla
        self.factura(d, hecho, pagar=False)                   # sin pagar: no es una venta
        r = self.medir()[self.plantilla.id]
        self.assertEqual((r['enviadas'], r['respondieron'], r['ventas']), (4, 1, 1))
        self.assertEqual(r['monto'], 100.0)
        self.assertEqual(self.medir()[self.cotizacion.id],
                         {'enviadas': 0, 'respondieron': 0, 'ventas': 0, 'monto': 0.0})

    def test_los_campos_de_la_plantilla_y_el_mes(self):
        a = self.chat('50760021111', 'ANA')
        self.mandada(a, ts=self.ahora - timedelta(minutes=5))
        self.mandada(self.chat('50760022222', 'BETO'), ts=self.ahora - timedelta(days=62))   # de hace dos meses
        self.escribe(a, self.ahora - timedelta(minutes=1))
        self.plantilla.invalidate_recordset()
        self.assertEqual((self.plantilla.enviadas_total, self.plantilla.respondieron_total), (2, 1))
        self.assertEqual((self.plantilla.enviadas_mes, self.plantilla.respondieron_mes), (1, 1))
        self.assertEqual((self.plantilla.ventas_mes, self.plantilla.ventas_total), (0, 0))

    def test_una_venta_es_de_la_plantilla_mas_reciente_antes_del_cobro_y_no_se_cuenta_dos_veces(self):
        a = self.chat('50760021111', 'ANA')
        self.mandada(a, self.plantilla, self.envio)
        self.mandada(a, self.cotizacion, self.envio + timedelta(days=5))
        self.factura(a, (self.envio + timedelta(days=8)).date())
        medidas = self.medir()
        self.assertEqual(medidas[self.plantilla.id]['ventas'], 0)
        self.assertEqual(medidas[self.cotizacion.id]['ventas'], 1)
        self.assertEqual(sum(m['ventas'] for m in medidas.values()), 1)

    def test_un_cobro_anterior_al_envio_no_es_una_venta_de_la_plantilla(self):
        a = self.chat('50760021111', 'ANA')
        self.mandada(a)
        self.factura(a, (self.envio - timedelta(days=3)).date())
        self.assertEqual(self.medir()[self.plantilla.id]['ventas'], 0)

    def test_una_devolucion_total_no_cuenta_y_una_parcial_resta(self):
        a = self.chat('50760021111', 'ANA')
        b = self.chat('50760022222', 'BETO')
        self.mandada(a)
        self.mandada(b)
        dia = (self.envio + timedelta(days=4)).date()
        total = self.factura(a, dia)
        total._reverse_moves([{'invoice_date': dia, 'date': dia}], cancel=True)
        parcial = self.factura(b, dia, precio=100.0)
        nota = parcial._reverse_moves([{'invoice_date': dia, 'date': dia}], cancel=False)
        nota.invoice_line_ids.write({'price_unit': 30.0})   # devolvió una parte
        nota.action_post()
        r = self.medir()[self.plantilla.id]
        self.assertEqual(r['ventas'], 1, 'la devuelta por completo no es una venta')
        self.assertEqual(r['monto'], 70.0, 'lo devuelto se resta')

    def test_lo_que_no_salio_no_se_mide(self):
        a = self.chat('50760021111', 'ANA')
        mensaje = self.mandada(a)
        mensaje.with_context(**{M.CLAVE_SISTEMA: True}).write({'estado_envio': 'fallido'})
        self.assertEqual(self.medir()[self.plantilla.id]['enviadas'], 0)

    def test_el_resultado_del_piloto_dice_sigue_o_todavia_no(self):
        self.ajustes.invalidate_recordset()
        self.assertIn('Todavía no se ha enviado', self.ajustes.plantillas_resultado)
        # Cinco envíos de este mes; tres ventas pagadas: el piloto sigue. Con dos, todavía no.
        ahora = fields.Datetime.now()
        convs = [self.chat(f'5076003000{n}', f'CLIENTE {n}') for n in range(5)]
        for conv in convs:
            self.mandada(conv, ts=ahora - timedelta(minutes=5))
        for conv in convs[:2]:
            self.factura(conv, fields.Date.today())
        self.ajustes.invalidate_recordset()
        self.assertEqual(self.ajustes.plantillas_ventas_mes, 2)
        self.assertIn('Por ahora 2 ventas', self.ajustes.plantillas_resultado)
        self.factura(convs[2], fields.Date.today())
        self.ajustes.invalidate_recordset()
        self.assertEqual(self.ajustes.plantillas_ventas_mes, 3)
        self.assertIn('El piloto sigue', self.ajustes.plantillas_resultado)
        # «Sigue» o «se apaga» es solo un letrero: no apaga nada solo.
        self.assertTrue(self.ajustes.plantillas_oficiales_activas)

    def test_si_la_medicion_falla_las_pantallas_siguen_abriendo(self):
        """Los Ajustes de Juan y la lista de plantillas nunca dependen de la cuenta de la medición."""
        registro = self.env.registry['dcasa.plantilla.meta']
        with patch.object(registro, '_medir', side_effect=RuntimeError('se cayó la cuenta')), \
                mute_logger('odoo.addons.dcasa_conversaciones.models.ajustes_plantillas',
                            'odoo.addons.dcasa_conversaciones.models.plantilla_meta'):
            self.ajustes.invalidate_recordset()
            self.assertIn('No se pudo calcular', self.ajustes.plantillas_resultado)
            self.plantilla.invalidate_recordset()
            self.assertEqual((self.plantilla.enviadas_total, self.plantilla.ventas_mes), (0, 0))
