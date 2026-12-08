"""Lo común de las pruebas de los agentes de IA de la Zona de Ataque: los perfiles (agente de la Zona, agente de
gerencia, un usuario con los dos), un caso con su chat del QR y las ayudas para llamar las herramientas como lo hace
el MCP.

El Worker de Juan, la guardia de salida y la salud del QR van simulados (``ZaCase``): nada sale a internet.
"""
from datetime import timedelta
from unittest.mock import patch

from odoo import fields
from odoo.addons.dcasa_brian.models.registro import herramienta
from odoo.addons.dcasa_conversaciones.models import crm_reglas as CRM
from odoo.tests import new_test_user

from .common import ZaCase

# Como los crea la pantalla «Agentes de IA»: el grupo de agente de Brian y el de su tipo.
GRUPOS_AGENTE_ZONA = 'base.group_user,dcasa_brian.group_agente_ia,dcasa_zona_ataque.group_za_agente'
GRUPOS_AGENTE_GERENCIA = 'base.group_user,dcasa_brian.group_agente_ia,dcasa_base.group_gerencia'
# Los dos perfiles en un mismo usuario: manda el de la Zona (el más restrictivo).
GRUPOS_AGENTE_DOBLE = GRUPOS_AGENTE_GERENCIA + ',dcasa_zona_ataque.group_za_agente'

TEXTO = "Buenos días, soy Hillary de D'CASA. ¿Pudiste ver la cama?"
RESPUESTA = 'Hola, sí tenemos la cama queen disponible. ¿Te la aparto?'
GRUPOS_DE_LA_ZONA_DE_PRUEBA = (('dcasa_zona_ataque.group_za_agente', 'sales_team.group_sale_manager',
                                'base.group_system'),)


@herramienta(
    nombre='prueba_za_pide_permiso', descripcion='Una de construcción que NO es segura con adjuntos (pide permiso).',
    parametros={'cliente': {'type': 'string', 'description': 'Cliente.'}}, requeridos=['cliente'],
    nivel='construccion', categoria='ventas', grupos=GRUPOS_DE_LA_ZONA_DE_PRUEBA, agentes=True)
def _h_prueba_za_pide_permiso(self, cliente):
    return {'hecho': True, 'cliente': cliente}


@herramienta(
    nombre='prueba_za_sin_permiso_de_stock', descripcion='Lee un modelo al que el agente no tiene acceso.',
    nivel='lectura', categoria='ventas', grupos=GRUPOS_DE_LA_ZONA_DE_PRUEBA, agentes=True)
def _h_prueba_za_sin_permiso_de_stock(self):
    self.env['stock.move'].search([], limit=1)   # sin permiso: AccessError con la lista de grupos de Odoo
    return {'ok': True}


@herramienta(
    nombre='prueba_za_cotizar', descripcion='Una cotización de mentira (la futura «za_cotizar»).',
    parametros={'cliente': {'type': 'string', 'description': 'Cliente.'},
                'producto': {'type': 'string', 'description': 'Producto.'},
                'precio': {'type': 'number', 'description': 'Precio.'},
                'descuento': {'type': 'number', 'description': 'Descuento en %.'},
                'caso_id': {'type': 'integer', 'description': 'El caso.'}},
    requeridos=['cliente'], nivel='construccion', categoria='ventas', grupos=GRUPOS_DE_LA_ZONA_DE_PRUEBA,
    agentes=True, segura_con_adjuntos=True)
def _h_prueba_za_cotizar(self, cliente, producto=None, precio=None, descuento=None, caso_id=None):
    return {'cotizado': True, 'cliente': cliente}


def abrir_las_herramientas_de_permiso(prueba):
    """Pone ``prueba_za_pide_permiso`` y ``prueba_za_sin_permiso_de_stock`` entre las que ve el agente de la Zona."""
    herramientas = type(prueba.env['brian.herramientas'])
    original = herramientas._za_herramientas
    prueba.startPatcher(patch.object(
        herramientas, '_za_herramientas',
        lambda s: original(s) | {'prueba_za_pide_permiso', 'prueba_za_sin_permiso_de_stock'}))
    prueba.startPatcher(patch.object(herramientas, '_h_prueba_za_pide_permiso', _h_prueba_za_pide_permiso, create=True))
    prueba.startPatcher(patch.object(herramientas, '_h_prueba_za_sin_permiso_de_stock',
                                     _h_prueba_za_sin_permiso_de_stock, create=True))


def abrir_la_cotizacion_de_prueba(prueba):
    """Anota ``prueba_za_cotizar`` donde las demás piezas (el cierre de ventas) anotarán las suyas: la lista de lo
    que ve el agente de la Zona y las dos listas de los bloqueos (cotización y cliente)."""
    herramientas = type(prueba.env['brian.herramientas'])
    agentes = type(prueba.env['brian.agentes'])
    original_herramientas = herramientas._za_herramientas
    original_cotizacion = agentes._za_herramientas_de_cotizacion
    original_cliente = agentes._za_herramientas_con_cliente
    prueba.startPatcher(patch.object(
        herramientas, '_za_herramientas', lambda s: original_herramientas(s) | {'prueba_za_cotizar'}))
    prueba.startPatcher(patch.object(
        agentes, '_za_herramientas_de_cotizacion', lambda s: original_cotizacion(s) | {'prueba_za_cotizar'}))
    prueba.startPatcher(patch.object(
        agentes, '_za_herramientas_con_cliente', lambda s: original_cliente(s) | {'prueba_za_cotizar'}))
    # El método se registra por el nombre de su función: ``_h_…``.
    prueba.startPatcher(patch.object(herramientas, '_h_prueba_za_cotizar', _h_prueba_za_cotizar, create=True))


class AgenteZaCase(ZaCase):
    """Los perfiles de agente y las ayudas para llamar herramientas como lo hace el MCP."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.agente_zona = new_test_user(cls.env, login='zm_agente_zona', name='Hark Zona', groups=GRUPOS_AGENTE_ZONA)
        cls.agente_gerencia = new_test_user(cls.env, login='zm_agente_gerencia', name='Claude Gerencia',
                                            groups=GRUPOS_AGENTE_GERENCIA)
        cls.agente_doble = new_test_user(cls.env, login='zm_agente_doble', name='Doble Perfil',
                                         groups=GRUPOS_AGENTE_DOBLE)
        cls.otro_agente_zona = new_test_user(cls.env, login='zm_otro_agente', name='Muse Zona',
                                             groups=GRUPOS_AGENTE_ZONA)
        # Una persona que usa Claude con su llave: persona de la Zona + agente de la Zona.
        cls.persona_con_llave = new_test_user(
            cls.env, login='zm_persona_llave', name='Pamela con Claude',
            groups='base.group_user,dcasa_zona_ataque.group_za_persona,dcasa_zona_ataque.group_za_agente,'
                   'dcasa_brian.group_agente_ia')

    # ------------------------------------------------------------------
    # Llamar herramientas como el MCP
    # ------------------------------------------------------------------

    def la_zona(self):
        """Los nombres de las herramientas de la Zona (con las de conversaciones y las del cierre), como los dice el
        punto de extensión: lo que ve un agente de la Zona además de la consulta."""
        return set(self.env['brian.herramientas']._za_herramientas())

    def herramientas(self, usuario):
        return self.env['brian.herramientas'].with_user(usuario)

    def nombres(self, usuario):
        return {e['name'] for e in self.herramientas(usuario).catalogo()}

    def correr(self, usuario, nombre, argumentos=None, **contexto):
        """Lo que hace el controlador del MCP: el estado del turno y el canal «mcp»."""
        herramientas = self.herramientas(usuario)
        estado = herramientas.estado_de_turno_mcp()
        herramientas = herramientas.with_context(brian_canal='mcp', brian_turno_estado=estado, **contexto)
        return herramientas.ejecutar(nombre, argumentos or {}, canal='mcp')

    def bien(self, usuario, nombre, argumentos=None, **contexto):
        resultado = self.correr(usuario, nombre, argumentos, **contexto)
        self.assertTrue(resultado.get('ok'), resultado)
        return resultado['datos']

    def bien_con_permiso(self, usuario, nombre, argumentos=None, persona=None, **contexto):
        """Una herramienta que un agente de IA NUNCA hace solo (``descartar_lead``, ``registrar_resultado`` perdida):
        queda «por confirmar», una persona la permite y corre COMO EL AGENTE. Devuelve sus datos."""
        pedido = self.correr(usuario, nombre, argumentos, **contexto)
        self.assertTrue(pedido.get('requiere_confirmacion'), pedido)
        permitido = self.herramientas(persona or self.persona).confirmar_de_agente(pedido['accion_id'])
        self.assertTrue(permitido.get('ok'), permitido)
        return permitido['datos']

    def mal(self, usuario, nombre, argumentos=None, **contexto):
        """El error (texto) de una llamada que NO debe salir bien."""
        resultado = self.correr(usuario, nombre, argumentos, **contexto)
        self.assertFalse(resultado.get('ok'), resultado)
        return resultado.get('error') or resultado.get('resumen') or ''

    def acciones(self, herramienta_, usuario=None):
        dominio = [('herramienta', '=', herramienta_)]
        if usuario:
            dominio.append(('create_uid', '=', usuario.id))
        return self.env['brian.accion'].sudo().search(dominio, order='id desc')

    # ------------------------------------------------------------------
    # Casos
    # ------------------------------------------------------------------

    def caso_de(self, nombre='Marta Zona', celular='61008001', persona=None):
        """Un cliente del WhatsApp oficial ya pasado a la Zona, de la persona dada (por omisión, Pamela):
        ``(partner, conv_oficial, lead, caso)``."""
        partner, conv, lead = self.cliente(nombre, celular, temperatura=CRM.CALIENTE)
        return partner, conv, lead, self.pasar(partner, conv, lead, persona=persona or self.persona)

    def caso_con_chat(self, nombre='Marta Zona', celular='61008001', respuesta='Sí, me interesa la cama queen'):
        """Un caso al que la persona ya le escribió por el QR y el cliente contestó; la persona soltó el turno (Juan
        lo tiene). Devuelve ``(partner, conv_oficial, lead, caso, chat_qr)``."""
        partner, conv, lead, caso = self.caso_de(nombre, celular)
        self.Caso.with_user(self.persona).za_enviar(caso.id, TEXTO)
        chat = caso.conversacion_id
        if respuesta:
            self.del_cliente(chat, respuesta, minutos=2)
        self.Caso.with_user(self.persona).za_devolver_al_asistente(caso.id)
        self.worker.reset_mock()
        return partner, conv, lead, caso, chat

    def enviados(self):
        return self.envios()

    def libro(self, caso, tipo=None):
        dominio = [('caso_id', '=', caso.id)] + ([('tipo', '=', tipo)] if tipo else [])
        return self.Evento.sudo().search(dominio, order='id')

    def llave_de(self, usuario):
        """Una llave de API con alcance ``brian`` (la única que el MCP acepta de un agente)."""
        return self.env['res.users.apikeys'].with_user(usuario).sudo()._generate(
            'brian', f'Llave de {usuario.login}', fields.Datetime.now() + timedelta(days=1))

    def pausar_agentes(self, pausar=True):
        self.env['ir.config_parameter'].sudo().set_param('dcasa_brian.agentes_pausados', 'True' if pausar else 'False')

    def telegram_con_botones(self, *usuarios):
        """Como ``telegram`` pero anota también los botones: ``[(chat_id, texto, botones)]``."""
        enviados = []
        Enlace = self.env['brian.telegram.enlace'].sudo()
        for n, usuario in enumerate(usuarios, start=1):
            Enlace.create({'user_id': usuario.id, 'chat_id': f'66{n}{usuario.id}'})
        parche = patch.object(type(Enlace), '_enviar', lambda _e, chat_id, texto, botones=None:
                              enviados.append((chat_id, texto, botones)) or {'ok': True})
        parche.start()
        self.addCleanup(parche.stop)
        return enviados

    def telegram(self, *usuarios):
        """Vincula el Telegram de cada usuario y devuelve la lista de lo que se le «enviaría» (nada sale a internet)."""
        enviados = []
        Enlace = self.env['brian.telegram.enlace'].sudo()
        for n, usuario in enumerate(usuarios, start=1):
            Enlace.create({'user_id': usuario.id, 'chat_id': f'77{n}{usuario.id}'})
        parche = patch.object(type(Enlace), '_enviar', lambda _e, chat_id, texto, botones=None:
                              enviados.append((chat_id, texto)) or {'ok': True})
        parche.start()
        self.addCleanup(parche.stop)
        return enviados
