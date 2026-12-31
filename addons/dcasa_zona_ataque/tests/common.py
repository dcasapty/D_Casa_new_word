"""Lo común de las pruebas de la Zona de Ataque: las personas, el QR conectado, la guardia de salida simulada y los
clientes.

Sin reloj propio: cada prueba congela el reloj (``freeze_time``). El puente real NO está conectado: todo se prueba con
el Worker falso de ``JuanCase`` y con la salud del QR simulada (``SALUD_QR``).
"""
import itertools
from contextlib import contextmanager
from datetime import timedelta
from unittest.mock import patch

from odoo import fields
from odoo.addons.dcasa_conversaciones.models import crm_reglas as CRM
from odoo.addons.dcasa_conversaciones.tests.common import respuesta_http
from odoo.addons.dcasa_sofia.tests.test_sofia_qr import SALUD_QR, SofiaQrCase
from odoo.addons.dcasa_zona_ataque.models import reglas as R
from odoo.addons.dcasa_zona_ataque.models.evento import CLAVE_ACCION_DE_BRIAN
from odoo.tests import new_test_user

AHORA = '2026-12-07 15:00:00'   # 10:00 a. m. en Panamá (un lunes)
GRUPOS_VENDEDORA = 'base.group_user,sales_team.group_sale_salesman'
# Las horas de espera de fábrica entre un seguimiento y el siguiente (48 y 72), tomadas al importar, antes de que
# ninguna prueba las cambie (ver ``ZaCase.CON_ESPERA_DE_SEGUIMIENTO``).
ESPERA_DE_FABRICA = (R.HORAS_DEL_PRIMER_SEGUIMIENTO, R.HORAS_DEL_SEGUNDO_SEGUIMIENTO)


def guardia_que_deja_pasar(texto, canal='whatsapp_qr', precios_ok=None, *, autor=None, zona=None,
                           precios_producto=None, existencias_ok=None, disponibilidad_ok=None, emojis_ok=None,
                           modo=None, ofertas_ok=None):
    """La guardia de salida de Juan (``dcasa.juan.cliente.revisar_texto``), simulada: deja pasar el texto tal cual."""
    return {'ok': True, 'texto': texto, 'quitado': [], 'avisos': [], 'causa': None}


class ZaCase(SofiaQrCase):
    """Personas de la Zona, un agente, vendedoras, Gerencia y el QR conectado.

    La espera de 48 y 72 horas entre un seguimiento y el siguiente (pedido de la dueña, 2026-12-10) está APAGADA aquí:
    casi todas las pruebas mandan dos mensajes seguidos para probar otra cosa (la pausa de Juan, un freno, la firma, el
    dinero) y no tratan de la espera. La clase que sí trata de ella pone ``CON_ESPERA_DE_SEGUIMIENTO = True``, y una
    prueba suelta usa ``with self.con_la_espera_de_fabrica():``. Un valor puesto en los Ajustes de la Zona
    (``horas_seguimiento_1/2``) manda siempre, tampoco aquí se toca.
    """

    CON_ESPERA_DE_SEGUIMIENTO = False
    # «Escribir sin esperas ni topes de insistencia» (Ajustes de la Zona, 2026-12-11) viene ENCENDIDO de fábrica, y
    # encendido quita justo las reglas que muchas pruebas de aquí ejercitan (el tope de tres, la espera, el «un solo
    # intento»): por eso se APAGA en la preparación de cada prueba (las reglas de antes, intactas). Las clases de
    # ``test_escribir_sin_esperas`` ponen ``True`` para probarlo encendido, o ``None`` para dejar el valor tal como lo
    # instala el módulo.
    ESCRIBIR_SIN_ESPERAS = False
    # «Firmar con el nombre del usuario que atiende el caso» (Ajustes de la Zona, 2026-12-11) viene ENCENDIDO de
    # fábrica; casi todas las pruebas de aquí fijan la firma de antes (la vendedora original: «Hillary Gómez» → «soy
    # Hillary»), así que se APAGA en la preparación de cada prueba. ``test_firma_por_usuario`` pone ``True`` para
    # probar la regla nueva (o ``None`` para dejar el valor tal como lo instala el módulo).
    FIRMA_POR_USUARIO = False

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Caso = cls.env['dcasa.za.caso']
        cls.Evento = cls.env['dcasa.za.evento']
        cls.Ruta = cls.env['dcasa.za.ruta']
        cls.persona = new_test_user(cls.env, login='za_persona', name='Pamela Zona',
                                    groups='base.group_user,dcasa_zona_ataque.group_za_persona')
        cls.persona2 = new_test_user(cls.env, login='za_persona2', name='Pilar Zona',
                                     groups='base.group_user,dcasa_zona_ataque.group_za_persona')
        cls.agente = new_test_user(cls.env, login='za_agente', name='Agente Hark',
                                   groups='base.group_user,dcasa_zona_ataque.group_za_agente')
        cls.vendedora2 = new_test_user(cls.env, login='za_vendedora2', name='Luisa Segunda', groups=GRUPOS_VENDEDORA)
        cls.admin = new_test_user(cls.env, login='za_admin', name='Admin Prueba',
                                  groups='base.group_user,base.group_system')
        cls.caja = new_test_user(cls.env, login='za_caja', name='Caja Prueba',
                                 groups='base.group_user,dcasa_base.group_caja')
        cls.vendedora.name = 'Hillary Gómez'
        cls.za = cls.env['dcasa.za.ajustes'].obtener()
        # «Cuenta lo que ella vende sin mensaje» rige desde que se instala (la hora real, no la congelada): aquí apagado
        # para que ninguna prueba dependa del día en que corre; ``test_venta_propia`` lo enciende.
        cls.za.venta_propia_desde = False
        # El envío masivo está apagado de fábrica (decisión del dueño, 2026-12-18); sus pruebas lo encienden aquí.
        cls.env['ir.config_parameter'].sudo().set_param('dcasa_zona_ataque.envio_masivo_encendido', '1')

    def setUp(self):
        super().setUp()
        # La guardia de salida es de otra pieza (Worker): aquí se simula; cada prueba puede cambiarla.
        parche = patch.object(type(self.env['dcasa.juan.cliente']), 'revisar_texto',
                              side_effect=guardia_que_deja_pasar)
        self.guardia = parche.start()
        self.addCleanup(parche.stop)
        # ``create_date`` y ``write_date`` salen de la hora de la BASE DE DATOS (``cr.now()``), que ``freeze_time`` no
        # congela. Con el reloj en «lunes 10:00 a. m.» y la base en otra hora, el código que mezcla las dos (el espacio
        # entre primeros mensajes, lo gastado en la hora…) veía filas «del futuro» o «del pasado» y las pruebas solo
        # pasaban antes de las 15:00 UTC de ese día (2026-12-07). Aquí las filas siguen el mismo reloj que el código.
        reloj = patch('odoo.sql_db.BaseCursor.now', lambda cursor: fields.Datetime.now())
        reloj.start()
        self.addCleanup(reloj.stop)
        if not self.CON_ESPERA_DE_SEGUIMIENTO:
            self._apagar_la_espera_de_seguimiento()
        if self.ESCRIBIR_SIN_ESPERAS is not None:
            self.env['dcasa.za.ajustes'].obtener().with_context(tracking_disable=True).write(
                {'escribir_sin_esperas': bool(self.ESCRIBIR_SIN_ESPERAS)})
        if self.FIRMA_POR_USUARIO is not None:
            self.env['dcasa.za.ajustes'].obtener().with_context(tracking_disable=True).write(
                {'firma_por_usuario': bool(self.FIRMA_POR_USUARIO)})
        self.salud.return_value = SALUD_QR
        # Cada envío trae su propio id (con el mismo id el Worker falso fusionaría todos los mensajes en uno solo).
        ids = itertools.count(1)
        self.worker.side_effect = lambda *a, **k: respuesta_http({'ok': True, 'id_mensaje': f'wamid.za.{next(ids)}'})

    def _apagar_la_espera_de_seguimiento(self):
        """Las horas de fábrica de la espera quedan en cero (con los Ajustes de la Zona vacíos): no hay mínimo entre un
        mensaje y el siguiente. ``HORAS_ESPERANDO_RESPUESTA`` (qué hay en la cola «Ya escritos») no se toca."""
        for nombre in ('HORAS_DEL_PRIMER_SEGUIMIENTO', 'HORAS_DEL_SEGUNDO_SEGUIMIENTO'):
            parche = patch.object(R, nombre, 0)
            parche.start()
            self.addCleanup(parche.stop)

    @contextmanager
    def con_la_espera_de_fabrica(self):
        """Dentro del ``with``, la espera vuelve a ser la de fábrica (48 y 72 horas) para esta prueba."""
        primera, segunda = ESPERA_DE_FABRICA
        with patch.object(R, 'HORAS_DEL_PRIMER_SEGUIMIENTO', primera), \
                patch.object(R, 'HORAS_DEL_SEGUNDO_SEGUIMIENTO', segunda):
            yield

    def por_el_mcp(self, usuario):
        """``dcasa.za.caso`` como lo usa ese usuario. Un agente de IA solo escribe en la Zona por sus herramientas del
        MCP (que dejan la acción de Brian en el contexto): así se simula esa puerta; una persona va directo."""
        Caso = self.Caso.with_user(usuario)
        if not usuario._brian_es_agente():
            return Caso
        accion = self.env['brian.accion'].with_user(usuario).sudo().with_context(brian_accion_sistema=True).create(
            {'herramienta': 'prueba_zona', 'canal': 'mcp', 'agente': True})
        return Caso.with_context(**{CLAVE_ACCION_DE_BRIAN: accion})

    # ------------------------------------------------------------------
    # Clientes y casos
    # ------------------------------------------------------------------

    def pasar(self, partner, conv, lead, motivo='caliente', **extra):
        """Abre el caso como lo haría Sofía (sin esperar su revisión)."""
        return self.Caso._abrir(partner, motivo, lead=lead, oficial=conv, texto='Preguntó y no cerró.', **extra)

    def caso_de(self, partner):
        return self.Caso.sudo().search([('partner_id', '=', partner.id)], order='id desc', limit=1)

    def cliente_de_la_zona(self, nombre='Marta Zona', celular='61005001', **kw):
        """Un cliente del WhatsApp oficial ya pasado a la Zona: ``(partner, conv, lead, caso)``."""
        partner, conv, lead = self.cliente(nombre, celular, temperatura=kw.pop('temperatura', CRM.CALIENTE), **kw)
        return partner, conv, lead, self.pasar(partner, conv, lead)

    def del_cliente(self, conv, texto='Hola, me interesa', minutos=0, canal=None, id_externo=None):
        """El cliente escribe (por el chat de ``conv`` o por el canal y el id dados) ``minutos`` después de ahora."""
        ts = (fields.Datetime.now() + timedelta(minutes=minutos)).replace(microsecond=0)
        return self.Conversacion._registrar_mensaje(self.datos(
            texto, canal=canal or conv.canal, id_externo=id_externo or conv.id_externo, autor='cliente', ts=ts))

    def mensajes_de(self, conv, usuario=None):
        Mensaje = self.Mensaje.with_user(usuario) if usuario else self.Mensaje.sudo()
        return Mensaje.search([('conversacion_id', '=', conv.id), ('tipo', '=', 'mensaje')], order='id')

    def revisar_y_pasar(self):
        """La revisión de Sofía (como si alguien tocara «Organizar con Sofía»)."""
        return self.Sofia.sudo()._analizar('boton')

    def escribio_la_vendedora(self, conv, horas, autor='vendedora'):
        """Un mensaje de la vendedora (o de Juan) en ese chat, hace ``horas``."""
        return self.Mensaje.create({
            'conversacion_id': conv.id, 'id_mensaje': f'za.{conv.id}.{horas}.{autor}', 'direccion': 'saliente',
            'autor': autor, 'tipo': 'mensaje', 'texto': 'Hola, ¿seguimos?', 'estado_envio': 'enviado',
            'ts': fields.Datetime.now() - timedelta(hours=horas),
            'usuario_id': self.vendedora.id if autor == 'vendedora' else False})
