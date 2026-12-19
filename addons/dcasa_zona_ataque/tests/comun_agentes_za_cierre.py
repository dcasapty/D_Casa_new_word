"""Lo común de las pruebas de las herramientas del CIERRE para los agentes de IA de la Zona: los perfiles de agente de
``AgenteZaCase`` con los productos, el tope, el envío, el PDF y los pasos de la venta de ``CierreCase``.

Ojo: aquí ``self.za`` es la API de la PERSONA (como en ``CierreCase``); los ajustes de la Zona son ``self.ajustes``.
"""
from contextlib import contextmanager
from types import SimpleNamespace
from unittest.mock import patch

from odoo import fields
from odoo.addons.dcasa_brian.models.registro import herramienta
from odoo.addons.dcasa_conversaciones.models import transaccion
from odoo.exceptions import UserError
from odoo.sql_db import BaseCursor

from .comun_agentes_za import GRUPOS_DE_LA_ZONA_DE_PRUEBA, TEXTO, AgenteZaCase
from .test_cierre_comun import CierreCase
from .test_cierre_pagos import foto_de_prueba
from .test_comprobante import TEXTO_PRIVADO, jpeg_de_prueba

ANTES = 'Zona: antes de confirmar'
DESPUES = 'Zona: despues de confirmar'


@herramienta(
    nombre='prueba_za_envia_y_falla',
    descripcion='Una que confirma la transacción por dentro, como un envío por el QR.',
    parametros={'caso_id': {'type': 'integer', 'description': 'El caso.'},
                'falla': {'type': 'boolean', 'description': 'Si se cae después de confirmar.'}},
    requeridos=['caso_id'], nivel='construccion', categoria='ventas', grupos=GRUPOS_DE_LA_ZONA_DE_PRUEBA,
    agentes=True, segura_con_adjuntos=True, confirma=True)
def _h_prueba_za_envia_y_falla(self, caso_id, falla=False):
    self._za_caso_para_herramienta(caso_id, abierto=True)
    Contacto = self.env['res.partner'].sudo()
    Contacto.create({'name': ANTES})
    self._confirmar_transaccion()   # como ``transaccion.confirmar`` antes de llamar al Worker
    Contacto.create({'name': DESPUES})
    if falla:
        raise UserError('Se cayó después de confirmar')
    return {'confirmado': True}


def abrir_la_herramienta_que_confirma(prueba):
    """Pone ``prueba_za_envia_y_falla`` entre las de la Zona (y entre las que piden un caso abierto)."""
    herramientas = type(prueba.env['brian.herramientas'])
    agentes = type(prueba.env['brian.agentes'])
    original_herramientas = herramientas._za_herramientas
    original_cliente = agentes._za_herramientas_con_cliente
    prueba.startPatcher(patch.object(
        herramientas, '_za_herramientas', lambda s: original_herramientas(s) | {'prueba_za_envia_y_falla'}))
    prueba.startPatcher(patch.object(
        agentes, '_za_herramientas_con_cliente', lambda s: original_cliente(s) | {'prueba_za_envia_y_falla'}))
    prueba.startPatcher(patch.object(
        herramientas, '_h_prueba_za_envia_y_falla', _h_prueba_za_envia_y_falla, create=True))


@contextmanager
def commit_de_verdad_del_http():
    """Lo mismo que ``commit_de_verdad`` (``test_cierre_comun.py``) pero para una petición HTTP de la prueba: ahí el
    cursor es un ``TestCursor`` aparte, cuyo ``commit`` y ``rollback`` ya simulan los de verdad sobre la transacción de
    la prueba (un COMMIT suelta el punto de guardado de la petición y PostgreSQL se lleva con él todos los savepoints
    abiertos después: el ``RELEASE`` de un ``with cr.savepoint()`` que lo rodee revienta). Lo único que hace falta es
    que ``transaccion.confirmar`` y ``transaccion.deshacer`` lleguen al cursor, y anotar CUÁNTOS savepoints había
    abiertos en cada uno. Devuelve ``SimpleNamespace(commits, rollbacks)``: listas con ese número."""
    simulador = SimpleNamespace(commits=[], rollbacks=[])
    abiertos = []
    savepoint_original = BaseCursor.savepoint
    confirmar_original, deshacer_original = transaccion.confirmar, transaccion.deshacer

    def savepoint(cr, flush=True):
        punto = savepoint_original(cr, flush)
        abiertos.append(punto)
        return punto

    def libres():
        return sum(1 for punto in abiertos if not punto.closed)

    def confirmar(env):
        simulador.commits.append(libres())
        return confirmar_original(env)

    def deshacer(env):
        simulador.rollbacks.append(libres())
        return deshacer_original(env)

    with patch.object(transaccion, 'modulo_odoo', SimpleNamespace(current_test=None)), \
            patch.object(BaseCursor, 'savepoint', savepoint), \
            patch.object(transaccion, 'confirmar', confirmar), patch.object(transaccion, 'deshacer', deshacer):
        yield simulador


class AgenteCierreCase(AgenteZaCase, CierreCase):

    def setUp(self):
        super().setUp()
        self.ajustes = self.env['dcasa.za.ajustes'].obtener()
        self.Comprobante = self.env['dcasa.za.comprobante']
        # Un cliente de la cola, de la persona, con su celular.
        self.partner, self.oficial, self.lead, self.caso = self.caso_de_persona('Marta Cierre', '61010001')
        # Con sus datos completos: el enlace de pago («web», «tarjeta», «yappy») solo sale así (2026-12-19).
        self.completar_datos(self.partner)

    def ultimo_envio(self):
        return self.envios()[-1]

    def con_foto(self):
        """La cama con su foto principal (y publicada, como la deja ``CierreCase``)."""
        self.cama.product_tmpl_id.image_1920 = foto_de_prueba()
        return self.cama.product_tmpl_id

    def cotizada_por_la_persona(self, caso=None, *productos):
        """Una cotización de borrador armada por la persona; deja libre el turno (para que actúe un agente)."""
        caso = caso or self.caso
        orden = self.cotizada(caso, *productos)
        self.soltar(caso)
        return orden

    def comprobante_pendiente(self):
        """El cliente manda su comprobante por el chat del QR y la persona lo manda a Caja: ``(orden, factura, mensaje,
        comprobante)``. Al final la persona devuelve el caso al asistente (queda libre para un agente)."""
        orden = self.confirmada(self.cotizada(self.caso))
        factura = self.facturada(orden)
        self.za.za_enviar(self.caso.id, TEXTO)
        adjunto = self.env['ir.attachment'].create({
            'name': 'comprobante.jpg', 'raw': jpeg_de_prueba(), 'mimetype': 'image/jpeg'})
        mensaje = self.Mensaje.create({
            'conversacion_id': self.caso.conversacion_id.id, 'id_mensaje': f'wamid.cmp.{adjunto.id}',
            'direccion': 'entrante', 'autor': 'cliente', 'tipo': 'mensaje', 'texto': TEXTO_PRIVADO,
            'estado_envio': 'recibido', 'ts': fields.Datetime.now(), 'adjunto_ids': [(6, 0, adjunto.ids)]})
        datos = self.za.za_enviar_comprobante_a_caja(self.caso.id, mensaje.id, orden.id, 'yappy')
        self.za.za_devolver_al_asistente(self.caso.id)   # la persona suelta el chat: Juan (o un agente) lo sigue
        return orden, factura, mensaje, self.Comprobante.browse(datos['comprobante']['id'])
