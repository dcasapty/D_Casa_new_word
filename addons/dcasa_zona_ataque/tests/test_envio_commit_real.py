"""El envío por el QR hace un COMMIT de verdad (regresión: «savepoint … does not exist» en la ráfaga y el envío masivo).

Fuera de pruebas, ``dcasa_conversaciones.models.transaccion.confirmar`` hace ``cr.commit()`` antes de llamar al Worker
(el Worker y el puente llaman de vuelta a Odoo y solo ven lo confirmado). Dentro de un test no hace nada, y por eso un
``with cr.savepoint()`` alrededor del envío pasaba las pruebas y reventaba en producción: el COMMIT se llevaba el
savepoint y el RELEASE de después fallaba aunque el mensaje SÍ había salido. Aquí el COMMIT y el ROLLBACK se simulan
sobre la transacción de la prueba (``PeticionReal``): lo que dependa de un savepoint abierto durante el envío falla
igual que en producción.
"""
from unittest.mock import patch

from freezegun import freeze_time
from psycopg2 import errors as pg

from odoo.addons.dcasa_conversaciones.models import transaccion
from odoo.exceptions import UserError
from odoo.tests import tagged
from odoo.tools import mute_logger

from .common import AHORA
from .common_envios import EnviosCase
from .test_lote import LoteCase

TEXTO = "Hola, soy Hillary de D'CASA. ¿Seguimos con tu cama?"


class CupoCase:
    """Lo común: lo gastado de verdad (sin los renglones en cero que deja una hora usada y devuelta)."""

    def gastados(self):
        return {c.hora.isoformat(sep=' '): c.enviados for c in self.env['dcasa.za.cupo'].sudo().search([])
                if c.enviados}

    def asientos(self):
        return self.env['dcasa.primer.contacto'].sudo().search_count([('motivo', '=', 'zona')])


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestElSimulador(EnviosCase):

    @mute_logger('odoo.sql_db')   # (el error es justo lo que se quiere ver)
    def test_un_savepoint_abierto_no_sobrevive_al_commit_de_verdad(self):
        """Esto es lo que pasaba en producción: confirma la forma del error para que las demás pruebas valgan."""
        error = None
        with self.peticion_real() as peticion:
            try:
                with self.env.cr.savepoint():
                    transaccion.confirmar(self.env)
            except pg.InvalidSavepointSpecification as fallo:
                error = fallo
            self.assertEqual(peticion.confirmaciones, 1)
        self.assertIsNotNone(error)
        self.assertIn('does not exist', str(error))

    def test_el_rollback_vuelve_al_ultimo_commit_y_lo_anterior_se_queda(self):
        Partner = self.env['res.partner']
        with self.peticion_real() as peticion:
            antes = Partner.create({'name': 'Antes del commit'})
            transaccion.confirmar(self.env)
            despues = Partner.create({'name': 'Despues del commit'})
            transaccion.deshacer(self.env)
            self.assertTrue(antes.exists())
            self.assertFalse(despues.exists())
            self.assertEqual((peticion.confirmaciones, peticion.deshechos), (1, 1))


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestRafagaConCommitReal(CupoCase, EnviosCase):

    def enviar(self, caso, texto=TEXTO):
        return self.Caso.with_user(self.persona).za_rafaga_enviar(caso.id, texto, 'medio')

    def intentar(self, caso):
        """``(resultado, error)`` de un toque con el COMMIT y el ROLLBACK de verdad."""
        resultado = error = None
        with self.peticion_real() as peticion:
            try:
                resultado = self.enviar(caso)
            except Exception as fallo:   # noqa: BLE001 — lo que se mira es justo cuál
                error = fallo
        return resultado, error, peticion

    def test_el_envio_inmediato_sale_y_no_revienta_con_el_commit_de_verdad(self):
        (_p, _c, _l, caso), = self.clientes_nuevos(1)
        resultado, error, peticion = self.intentar(caso)
        self.assertIsNone(error, f'el envío salió: no puede fallar después ({error!r})')
        self.assertTrue(resultado['enviado'] and not resultado['ya_estaba'])
        self.assertGreaterEqual(peticion.confirmaciones, 2, 'el lugar se confirmó solo y el envío confirmó el suyo')
        self.assertEqual(len(self.envios()), 1)
        self.assertEqual((caso.etapa, resultado['tanda']['enviados']), ('contactado', 1))
        self.assertEqual(self.gastados(), {'2026-12-07 15:00:00': 1})
        self.assertEqual(self.Evento.search_count([('caso_id', '=', caso.id), ('tipo', '=', 'rafaga')]), 1)

    def test_un_doble_clic_con_el_commit_de_verdad_no_sale_dos_veces_ni_gasta_dos_lugares(self):
        (_p, _c, _l, caso), = self.clientes_nuevos(1)
        primero, error, _ = self.intentar(caso)
        self.assertIsNone(error)
        segundo, error, _ = self.intentar(caso)
        self.assertIsNone(error)
        self.assertTrue(segundo['ya_estaba'])
        self.assertEqual((len(self.envios()), self.gastados()), (1, {'2026-12-07 15:00:00': 1}))
        self.assertTrue(primero['enviado'])

    def test_un_freno_antes_del_commit_del_envio_devuelve_el_lugar(self):
        (partner, _c, _l, caso), = self.clientes_nuevos(1)
        partner.dcasa_no_contactar = True
        resultado, error, peticion = self.intentar(caso)
        self.assertIsNone(resultado)
        self.assertIsInstance(error, UserError)
        self.assertIn('pidió que no le escribamos', str(error))
        self.assertEqual((peticion.deshechos, self.envios(), self.gastados()), (1, [], {}))

    def test_si_falla_con_el_asiento_ya_escrito_el_rollback_se_lo_lleva_y_el_lugar_vuelve(self):
        (_p, _c, _l, caso), = self.clientes_nuevos(1)
        conversacion = type(self.env['dcasa.conversacion'])
        with patch.object(conversacion, 'enviar_respuesta', side_effect=UserError('Se cayó a medias.')):
            resultado, error, peticion = self.intentar(caso)
        self.assertIn('Se cayó a medias', str(error))
        self.assertEqual((peticion.deshechos, self.envios(), self.gastados(), self.asientos()), (1, [], {}, 0))
        self.assertEqual(caso.etapa, 'nuevo')
        otra, error, _ = self.intentar(caso)   # y el cliente sigue pudiendo recibir su mensaje
        self.assertIsNone(error)
        self.assertEqual((otra['enviado'], self.gastados(), self.asientos()), (True, {'2026-12-07 15:00:00': 1}, 1))

    def test_si_falla_despues_del_commit_el_mensaje_queda_y_el_lugar_se_queda_gastado(self):
        (_p, _c, _l, caso), = self.clientes_nuevos(1)
        with patch.object(type(self.Caso), '_za_fila', side_effect=RuntimeError('después de enviar')):
            resultado, error, peticion = self.intentar(caso)
        self.assertIsInstance(error, RuntimeError)
        self.assertEqual(len(self.envios()), 1, 'el mensaje salió: no se pierde por un error de después')
        self.assertEqual(self.gastados(), {'2026-12-07 15:00:00': 1}, 'y su lugar de la hora queda gastado')
        self.assertEqual((peticion.deshechos, self.asientos()), (1, 1))

    def test_con_el_tope_lleno_no_sale_y_no_hay_commit_ni_rollback_de_mas(self):
        self.za.rafaga_por_hora = 1
        a, b = (fila[3] for fila in self.clientes_nuevos(2))
        _, error, _ = self.intentar(a)
        self.assertIsNone(error)
        _, error, peticion = self.intentar(b)
        self.assertIn('tope de 1', str(error))
        self.assertEqual((peticion.confirmaciones, peticion.deshechos), (0, 0))
        self.assertEqual((len(self.envios()), self.gastados()), (1, {'2026-12-07 15:00:00': 1}))


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestLoteConCommitReal(CupoCase, LoteCase):

    def armar(self, cuantos, limite=10):
        self.za.rafaga_por_hora = limite
        self.clientes_nuevos(cuantos)
        self.arma_sofia()
        return self.lote_de()

    def aprobar_en_real(self, lote):
        resultado = error = None
        with self.peticion_real() as peticion:
            try:
                resultado = self.aprobar(lote)
            except Exception as fallo:   # noqa: BLE001 — lo que se mira es justo cuál
                error = fallo
        return resultado, error, peticion

    def test_aprobar_con_el_commit_de_verdad_el_primero_sale_y_el_resto_se_programa(self):
        lote = self.armar(4, limite=3)
        resultado, error, peticion = self.aprobar_en_real(lote)
        self.assertIsNone(error, f'la aprobación no puede fallar con el COMMIT del envío ({error!r})')
        self.assertEqual((resultado['enviadas'], resultado['programadas'], resultado['saltadas'], resultado['faltan']),
                         (1, 3, 0, 0))
        self.assertEqual(self.estados(lote), ['enviada'] + ['programada'] * 3)
        self.assertEqual((lote.estado, len(self.envios())), ('aprobado', 1))
        self.assertGreaterEqual(peticion.confirmaciones, 4, 'cada renglón confirma su lugar antes de enviar')
        self.assertEqual(self.gastados(), {'2026-12-07 15:00:00': 3, '2026-12-07 16:00:00': 1})
        self.assertEqual(self.asientos(), 4)

    def test_un_renglon_que_falla_antes_del_commit_se_salta_con_su_porque_y_los_demas_siguen(self):
        lote = self.armar(3)

        def guardia(texto, canal='whatsapp_qr', precios_ok=None, **kw):
            if 'Hola Beto' in texto:
                return {'ok': False, 'texto': '', 'quitado': ['algo'], 'avisos': [], 'causa': 'revision'}
            return {'ok': True, 'texto': texto, 'quitado': [], 'avisos': [], 'causa': None}
        self.guardia.side_effect = guardia
        resultado, error, peticion = self.aprobar_en_real(lote)
        self.assertIsNone(error)
        self.assertEqual((resultado['saltadas'], resultado['faltan']), (1, 0))
        self.assertEqual(self.estados(lote), ['enviada', 'saltada', 'programada'])
        self.assertIn('La guardia de salida no dejó enviar', self.lineas(lote)[1].motivo_salto)
        self.assertEqual(peticion.deshechos, 1)
        self.assertEqual(self.gastados(), {'2026-12-07 15:00:00': 2}, 'el lugar del que no salió se devolvió')
        self.assertEqual((len(self.envios()), self.asientos()), (1, 2))

    def test_un_error_inesperado_con_el_asiento_escrito_salta_solo_a_ese_renglon_y_no_deja_nada_a_medias(self):
        lote = self.armar(3)
        original = type(self.env['dcasa.conversacion']).enviar_respuesta

        def enviar_respuesta(conversacion, conv_id, texto, *args, **kwargs):
            if 'Hola Beto' in texto:
                raise ValueError('un error que nadie esperaba')
            return original(conversacion, conv_id, texto, *args, **kwargs)
        with patch.object(type(self.env['dcasa.conversacion']), 'enviar_respuesta', enviar_respuesta), \
                self.assertLogs('odoo.addons.dcasa_zona_ataque.models.lote_api', level='ERROR'):
            resultado, error, peticion = self.aprobar_en_real(lote)
        self.assertIsNone(error)
        self.assertEqual(self.estados(lote), ['enviada', 'saltada', 'programada'])
        self.assertIn('error inesperado', self.lineas(lote)[1].motivo_salto)
        self.assertEqual((self.gastados(), self.asientos()), ({'2026-12-07 15:00:00': 2}, 2))
        self.assertEqual(self.Mensaje.sudo().search_count([('autor', '=', 'vendedora'), ('tipo', '=', 'mensaje')]), 2)
        self.assertGreaterEqual(peticion.deshechos, 1)

    def test_un_choque_de_concurrencia_se_deja_subir_para_que_odoo_repita_y_lo_hecho_se_queda(self):
        lote = self.armar(3)
        original = type(self.Caso)._za_enviar
        llamadas = []

        def enviar(caso, caso_id, texto, programar_para, usuario, *args, **kwargs):
            llamadas.append(caso_id)
            if len(llamadas) == 2:
                raise pg.SerializationFailure('could not serialize access due to concurrent update')
            return original(caso, caso_id, texto, programar_para, usuario, *args, **kwargs)
        with patch.object(type(self.Caso), '_za_enviar', enviar):
            _, error, _ = self.aprobar_en_real(lote)
        self.assertIsInstance(error, pg.SerializationFailure)
        self.assertEqual(self.estados(lote), ['enviada', 'pendiente', 'pendiente'])
        self.assertEqual((self.gastados(), self.asientos()), ({'2026-12-07 15:00:00': 1}, 1))
        resultado, error, _ = self.aprobar_en_real(lote)   # Odoo repite la petición: sigue donde se quedó
        self.assertIsNone(error)
        self.assertEqual(resultado['faltan'], 0)
        self.assertEqual(self.estados(lote)[0], 'enviada')
        self.assertTrue(set(self.estados(lote)[1:]) <= {'enviada', 'programada'}, self.estados(lote))
        self.assertEqual(len(self.mensajes_de_la_zona()), 3, 'cada cliente recibió un solo mensaje')
