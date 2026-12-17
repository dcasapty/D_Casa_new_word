"""Tres versiones de un mensaje para un cliente de la Zona: suave · medio · directo (docs/ZONA_DE_ATAQUE.md).

``za_sugerencias(caso_id)`` le pide a Juan (el Worker) tres versiones del próximo mensaje, en la voz «de pana» del modo
Zona (la llave ``zona`` del contrato C1: firma con el nombre de la vendedora original, descuento solo hasta el tope
de la Zona, nunca confirma pagos). NO ENVÍA NADA: la persona escoge una, la edita si quiere y la manda por
``za_enviar`` o por la ráfaga, que pasan por la guardia de salida y todos los frenos.

* Lo que escribió el cliente viaja al Worker como DATO (la lista ``mensajes``), nunca como instrucción: son los mensajes
  del chat del QR y, solo como contexto, los del WhatsApp oficial de los últimos 7 días. Un comprobante o una cédula
  viaja sin su texto (``_mensajes_para_sugerir``).
* Si el Worker no está, no contesta o falla, devuelve ``ok=False`` con la causa y un aviso en palabras sencillas:
  NUNCA se inventa un texto en su lugar.
"""
import logging
from datetime import timedelta

from odoo import api, fields, models
from odoo.addons.dcasa_conversaciones.models import horario as H
from odoo.addons.dcasa_conversaciones.models import seguimiento_qr as Q
from odoo.addons.dcasa_conversaciones.models.conversacion_panel_extra import AVISOS_DE_SUGERIR
from odoo.addons.dcasa_sofia.models import redaccion as RR_IA
from odoo.addons.dcasa_sofia.models import reglas as RS
from odoo.exceptions import UserError

from . import rafaga_reglas as RR

_logger = logging.getLogger(__name__)

MAX_MENSAJES_DEL_QR = 14        # los mismos que usa «Sugerir» de Juan
MAX_MENSAJES_DEL_OFICIAL = 10   # solo de contexto
MAX_MENSAJES_EN_TOTAL = 24      # el Worker acepta hasta 30
MAX_AVISOS = 5


class ZaCasoSugerencias(models.Model):
    _inherit = 'dcasa.za.caso'

    @api.model
    def za_sugerencias(self, caso_id, tono=None):
        """Tres versiones (suave · medio · directo) del próximo mensaje para este cliente, en el modo Zona de Juan.
        Devuelve ``{ok, versiones: [{tono, texto}], avisos, modelo, causa}`` y, si no llegaron, ``ok=False`` con la
        ``causa``, un ``aviso`` en español y ``reintentar``. No envía ni guarda nada; tampoco cambia el turno.

        ``tono`` (opcional; la fila «Sugerencias: Suave · Medio · Directo» de la pantalla): el que pidió la persona. La
        versión de ese tono va PRIMERO y la respuesta lo repite en ``tono``; las otras dos vienen detrás para cambiar de
        tono sin volver a llamar a Juan. Sin ``tono``, todo queda como antes (el orden de siempre y sin la llave)."""
        if tono is not None and tono not in RR.TONOS:
            raise UserError(self.env._('El tono tiene que ser uno de: %s.', ', '.join(RR.TONOS)))
        self._za_quien()
        caso = self._za_caso_para(caso_id)
        respuesta = caso._za_versiones()
        if tono is not None:
            respuesta['tono'] = tono
            respuesta['versiones'] = sorted(respuesta['versiones'], key=lambda v: v['tono'] != tono)
        return respuesta

    def _za_mensajes_para_sugerir(self):
        """Los mensajes que se le pasan al Worker: los del QR y, de contexto, los del oficial de los últimos 7 días,
        todos en orden de hora y sin lo que está programado, las notas internas ni lo sensible."""
        self.ensure_one()
        qr, oficial = self.conversacion_id.sudo(), self.conversacion_oficial_id.sudo()
        desde = fields.Datetime.now() - timedelta(days=Q.DIAS_DE_CONTEXTO)
        mensajes = []
        if oficial:
            mensajes += [m for m in oficial._mensajes_para_sugerir(MAX_MENSAJES_DEL_OFICIAL)
                         if H.de_iso(m['ts']) >= desde]
        if qr:
            mensajes += qr._mensajes_para_sugerir(MAX_MENSAJES_DEL_QR)
        mensajes.sort(key=lambda m: m['ts'])
        return mensajes[-MAX_MENSAJES_EN_TOTAL:]

    def _za_peticion(self, mensajes, interes_extra=''):
        """Lo que se le pide a Juan para este caso, listo para ``sugerir_versiones``: los mensajes ya leídos, el nombre
        de pila, lo que le interesó (más ``interes_extra``: su cotización o apartado, sin precios), las etiquetas y la
        llave ``zona`` del contrato C1."""
        self.ensure_one()
        caso = self.sudo()
        qr, oficial = caso.conversacion_id.sudo(), caso.conversacion_oficial_id.sudo()
        base = oficial if oficial.oportunidad_id or not qr else qr
        partner = caso.partner_id.sudo()
        Conversacion = self.env['dcasa.conversacion']
        interes = base._interes_para_sugerir() if base else (caso.lead_id.sudo().name or '')
        return {
            'conversacion_id': qr.id or oficial.id or caso.id, 'canal': Q.CANAL_QR,
            'id_externo': Conversacion._dcasa_celular_de(partner, oficial or None), 'mensajes': mensajes,
            'nombre': RS.primer_nombre(partner.name), 'interes': RR_IA.interes_corto(interes_extra, interes),
            'etiquetas': sorted(set((qr | oficial).etiqueta_ids.mapped('name'))),
            'zona': (qr or Conversacion)._za_llave_zona(caso),
        }

    def _za_versiones(self, interes_extra=''):
        """Lo de ``za_sugerencias`` para este caso (ya comprobado el permiso)."""
        self.ensure_one()
        caso = self.sudo()
        mensajes = caso._za_mensajes_para_sugerir()
        if not any(m['autor'] == 'cliente' for m in mensajes):
            return self._za_sin_versiones('sin_cliente')
        peticion = caso._za_peticion(mensajes, interes_extra)
        respuesta = self.env['dcasa.juan.cliente'].sugerir_versiones(
            peticion.pop('conversacion_id'), peticion.pop('canal'), peticion.pop('id_externo'),
            peticion.pop('mensajes'),
            **peticion)
        if not respuesta.get('ok'):
            return self._za_sin_versiones(respuesta.get('causa') or 'error')
        orden = {tono: n for n, tono in enumerate(RR.TONOS)}
        versiones = sorted(
            ({'tono': v['tono'], 'texto': v['texto']} for v in respuesta.get('versiones') or ()),
            key=lambda v: orden.get(v['tono'], len(orden)))
        if not versiones:
            return self._za_sin_versiones('vacio')
        _logger.info('Zona de Ataque: %d versiones del mensaje del caso %s (modelo %s).', len(versiones), caso.id,
                     str(respuesta.get('modelo') or '-')[:60])
        return {'ok': True, 'versiones': versiones,
                'avisos': [str(a)[:200] for a in (respuesta.get('avisos') or []) if isinstance(a, str)][:MAX_AVISOS],
                'modelo': str(respuesta.get('modelo') or '')[:80], 'causa': None}

    @api.model
    def _za_sin_versiones(self, causa):
        """Cuando no llegaron las versiones: la causa, el aviso en palabras sencillas y si tiene sentido reintentar.
        Nunca un texto inventado."""
        aviso, reintentar = AVISOS_DE_SUGERIR.get(causa) or AVISOS_DE_SUGERIR['error']
        return {'ok': False, 'versiones': [], 'avisos': [], 'modelo': '', 'causa': causa, 'aviso': aviso,
                'reintentar': reintentar}

    def _za_primer_mensaje(self):
        """El primer mensaje del envío masivo para este cliente (su plantilla con su nombre y su producto), o ``''`` si
        no se pudo armar. No es una sugerencia de IA: es el texto de Gerencia con los datos de la ficha."""
        self.ensure_one()
        textos = self.env['dcasa.za.plantilla']._textos()
        filas = self.env['dcasa.za.lote']._filas_para(self.sudo(), textos)
        return filas[0]['texto'] if filas else ''
