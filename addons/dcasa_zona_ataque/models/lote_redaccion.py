"""Los mensajes del envío masivo los REDACTA LA IA (la plantilla es solo el respaldo).

Cada renglón del lote nace con el texto de la plantilla (``lote.py``: rápido y garantizado). Aquí está el segundo paso:

* un cron corto (``_cron_redactar_con_ia``), en tandas pequeñas y con tiempo máximo, le pide a Juan en modo Zona
  (``dcasa.juan.cliente.sugerir_versiones``, la versión «medio») el mensaje de cada cliente con los últimos mensajes de
  su chat del QR y del oficial (de los últimos 7 días, de contexto), lo que le interesó (su cotización o apartado, sin
  precios) y la llave ``zona`` (firma de la vendedora original, voz de pana, las reglas de la Zona);
* el texto de la IA solo entra si pasa: sin ``[CONFIRMAR…]`` ni llaves sin llenar, de un largo que cabe con la frase de
  baja y por la guardia de salida. Si no (o si no hay IA, no contesta o el cliente no tiene mensajes que leer), el
  renglón se queda con la plantilla y dice por qué (``ia_nota``): es un respaldo, no un error;
* la persona ve en cada renglón quién lo escribió (``texto_de``), puede pedirle a la IA que lo redacte de nuevo
  (``za_lote_redactar``) o EDITARLO (``za_lote_editar``: pasa por la guardia como todo lo que sale);
* un fallo de un cliente no frena a los demás ni toca la corrida de Sofía; nada de esto envía nada: lo que sale es lo
que tenga cada renglón al aprobar (``za_lote_aprobar``), por ``_za_enviar`` como siempre.

El gasto de IA lo cuenta el Worker de Juan (cada llamada queda en su registro y respeta su presupuesto); aquí se hacen
pocas llamadas, de a una, y la vuelta se detiene si Juan está apagado o falla seguido.
"""
import logging

from psycopg2.errors import LockNotAvailable

from odoo import api, models
from odoo.addons.dcasa_conversaciones.models import seguimiento_qr as Q
from odoo.addons.dcasa_sofia.models import redaccion as RR_IA
from odoo.exceptions import UserError
from odoo.tools import SQL

from . import plantilla as P
from .caso_api import _entero

_logger = logging.getLogger(__name__)

# Lo que cabe del mensaje de la IA: todo el primer mensaje (ya no lleva frase de baja al final).
LARGO_MAXIMO_DE_LA_IA = Q.MAX_PRIMER_MENSAJE
MAX_TEXTO_EDITADO = 900


class ZaLoteLineaRedaccion(models.Model):
    _inherit = 'dcasa.za.lote.linea'

    # ------------------------------------------------------------------
    # Lo que la IA necesita saber de este renglón
    # ------------------------------------------------------------------

    def _ia_interes(self):
        """Su cotización o apartado dicho con productos (nunca precios): le sirve a la IA para hablar de lo que le
        interesó."""
        self.ensure_one()
        orden = self.orden_id.sudo()
        if not orden:
            return ''
        nombres = [linea.product_id._dcasa_nombre_cliente() for linea in orden.order_line
                   if not linea.display_type and linea.product_id]
        producto = P.producto_de(nombres)
        if self.plantilla == 'masivo_apartado':
            return self.env._('Dejó un apartado (%(orden)s): %(producto)s', orden=orden.name, producto=producto)
        return self.env._('Tiene una cotización abierta (%(orden)s): %(producto)s', orden=orden.name,
                          producto=producto)

    def _ia_se_puede_redactar(self, a_mano=False):
        """¿Este renglón todavía acepta un texto nuevo de la IA? Solo en una lista en borrador y sin que la persona lo
        haya tocado (con «Redactar de nuevo» a mano, sí aunque lo haya editado: ella lo pidió)."""
        self.ensure_one()
        linea = self.sudo()
        if linea.estado != 'borrador' or linea.lote_id.estado != 'borrador':
            return False
        caso = linea.caso_id
        if not caso.abierto or caso.etapa != 'nuevo' or caso.contactado_en:
            return False
        return a_mano or (linea.ia_pendiente and linea.texto_de == 'plantilla')

    def _ia_pedir_texto(self):
        """``{ok, texto, causa, modelo}``: le pide a Juan (modo Zona) el mensaje de este cliente y lo pasa por las
        reglas y la guardia. Lee mucho y no escribe nada."""
        self.ensure_one()
        caso = self.sudo().caso_id.sudo()
        Red = self.env['dcasa.sofia.redaccion']
        mensajes = caso._za_mensajes_para_sugerir()
        peticion = caso._za_peticion(mensajes, self._ia_interes())
        zona = peticion['zona']
        resultado = Red._ia_pedir(
            peticion.pop('conversacion_id'), peticion.pop('canal'), peticion.pop('id_externo'),
            peticion.pop('mensajes'),
            peticion.pop('nombre'), peticion.pop('interes'), peticion.pop('etiquetas'), zona=zona,
            largo_maximo=LARGO_MAXIMO_DE_LA_IA,
            # Es el primer mensaje que recibe este cliente por el QR: cálido, con su nombre, lo que preguntó y una sola
            # pregunta (pedido del equipo, 2026-12-14). Sin precios ni ofertas que no traiga una herramienta.
            primer_mensaje=True)
        if not resultado['ok']:
            return resultado
        guardia = Red._ia_guardia(
            resultado['texto'], Q.CANAL_QR, precios_ok=caso._precios_permitidos_en(resultado['texto']), zona=zona)
        if guardia['causa']:
            return {**resultado, 'ok': False, 'texto': '', 'causa': guardia['causa']}
        return {**resultado, 'texto': guardia['texto']}

    # ------------------------------------------------------------------
    # Redactar (el cron y «Redactar de nuevo»)
    # ------------------------------------------------------------------

    def _redactar_con_ia(self, a_mano=False):
        """Redacta este renglón con la IA. Devuelve ``{'veredicto': 'ia' | 'respaldo' | 'omitido', 'causa'}``:
        ``omitido`` si ya no tocaba (la persona lo editó, lo quitó o aprobó la lista mientras la IA escribía). Si la IA
        no sirve, el texto NO cambia: queda la plantilla (o lo que ya había) y la nota dice por qué."""
        self.ensure_one()
        linea = self.sudo()
        if not linea._ia_se_puede_redactar(a_mano):
            return {'veredicto': 'omitido', 'causa': ''}
        resultado = linea._ia_pedir_texto()
        # Mientras la IA escribía (hasta ~1 minuto) la persona pudo tocar el renglón: se mira otra vez y se toma su
        # candado. Si otra petición ya lo tiene, se deja en paz (no se pisa lo suyo).
        linea.invalidate_recordset()
        self.env.cr.execute(SQL('SELECT id FROM dcasa_za_lote_linea WHERE id = %s FOR UPDATE SKIP LOCKED', linea.id))
        if not self.env.cr.fetchone():
            return {'veredicto': 'omitido', 'causa': ''}
        linea.invalidate_recordset()
        if not linea._ia_se_puede_redactar(a_mano):
            return {'veredicto': 'omitido', 'causa': ''}
        intentos = linea.ia_intentos + 1
        if resultado['ok']:
            linea.write({'texto': resultado['texto'], 'texto_de': 'ia', 'ia_pendiente': False, 'ia_nota': False,
                         'ia_intentos': intentos, 'ia_modelo': resultado['modelo']})
            return {'veredicto': 'ia', 'causa': ''}
        causa = resultado['causa']
        valores = {'ia_intentos': intentos if causa not in RR_IA.CAUSAS_QUE_PARAN else linea.ia_intentos}
        if linea.texto_de == 'plantilla':
            valores['ia_nota'] = RR_IA.nota_de(causa)
        if a_mano or causa in RR_IA.CAUSAS_DEFINITIVAS or intentos >= RR_IA.INTENTOS_DEL_CRON:
            valores['ia_pendiente'] = False
        linea.write(valores)
        return {'veredicto': 'respaldo', 'causa': causa}

    @api.model
    def _cron_redactar_con_ia(self):
        """Cada pocos minutos: la IA redacta, de a pocos, los mensajes de las listas en borrador que todavía tienen su
        plantilla. Devuelve ``{'ia', 'respaldo', 'omitidos', 'paro'}``."""
        Red = self.env['dcasa.sofia.redaccion']
        listo, causa = Red._ia_listo()
        vacio = {'ia': 0, 'respaldo': 0, 'omitidos': 0, 'paro': ''}
        if not listo or self.env['dcasa.za.ajustes'].obtener().pausada:
            return {**vacio, 'paro': causa or 'pausada'}
        lineas = self.sudo().search([
            ('estado', '=', 'borrador'), ('ia_pendiente', '=', True), ('texto_de', '=', 'plantilla'),
            ('lote_id.estado', '=', 'borrador'), ('ia_intentos', '<', RR_IA.INTENTOS_DEL_CRON)],
            order='lote_id, secuencia, id', limit=RR_IA.RENGLONES_POR_CORRIDA)
        if not lineas:
            return vacio
        return Red._ia_corrida(lineas, lambda linea: linea._redactar_con_ia())


class ZaCasoLoteTexto(models.Model):
    _inherit = 'dcasa.za.caso'

    @api.model
    def _za_linea_del_borrador(self, linea_id, usuario, bloquear=False):
        """``(renglón, lista)`` de un cliente de una lista que todavía se puede cambiar. Errores en español."""
        linea_id = _entero(linea_id, 'linea_id', minimo=1)
        linea = self.env['dcasa.za.lote.linea'].sudo().browse(linea_id).exists()
        if not linea:
            raise UserError(self.env._('Ese cliente ya no está en la lista.'))
        lote = self._za_lote_para(linea.lote_id.id, usuario)
        if bloquear:
            self._za_bloquear_linea(linea)
            linea.invalidate_recordset()
        if lote.estado != 'borrador' or linea.estado != 'borrador':
            raise UserError(self.env._('El mensaje de %s ya no se puede cambiar: la lista ya se aprobó o ya no sale.',
                                       linea.partner_id.display_name))
        return linea, lote

    @api.model
    def _za_bloquear_linea(self, linea):
        """El candado de la base del renglón (``FOR UPDATE NOWAIT``): la IA, otra pantalla o la aprobación no lo
        pisan."""
        try:
            with self.env.cr.savepoint(flush=False):
                self.env.cr.execute('SELECT id FROM dcasa_za_lote_linea WHERE id = %s FOR UPDATE NOWAIT', [linea.id])
        except LockNotAvailable:
            raise UserError(self.env._('Alguien más está cambiando este mensaje en este momento. Vuelve a mirar en '
                                       'unos segundos.')) from None

    @api.model
    def za_lote_redactar(self, linea_id):
        """«Redactar de nuevo con IA»: Juan escribe otra vez el mensaje de este cliente (la persona de la Zona o
        Gerencia, solo en una lista en borrador). Devuelve ``{ok, causa, aviso, linea, lote}``: con ``ok=False`` el
        texto no cambió y ``aviso`` dice por qué en palabras sencillas (nunca se inventa un texto)."""
        usuario = self._za_quien(permitir_agente=False)
        linea, lote = self._za_linea_del_borrador(linea_id, usuario, bloquear=True)
        if linea.ia_intentos >= RR_IA.MAX_INTENTOS_POR_MENSAJE:
            raise UserError(self.env._(
                'Ya se le pidió muchas veces a la IA el mensaje de %s. Escríbelo tú (botón Editar).',
                linea.partner_id.display_name))
        listo, causa = self.env['dcasa.sofia.redaccion']._ia_listo()
        resultado = linea._redactar_con_ia(a_mano=True) if listo else {'veredicto': 'respaldo', 'causa': causa}
        linea.invalidate_recordset()
        ok = resultado['veredicto'] == 'ia'
        if ok:
            self.env['dcasa.za.evento']._anotar(
                linea.caso_id, 'masivo', self.env['dcasa.conversacion']._za_canal_de(usuario),
                self.env._('%s pidió que la IA redactara de nuevo su mensaje del envío masivo.', usuario.name), usuario,
                datos={'lote_id': lote.id, 'linea_id': linea.id})
        return {'ok': ok, 'causa': None if ok else resultado['causa'],
                'aviso': '' if ok else self.env._('La IA no pudo redactarlo: %s Queda el texto que ya tenía.',
                                                  RR_IA.nota_de(resultado['causa'])),
                'linea': linea._como_dict(), 'lote': self._za_lote_como_dict(lote, usuario)}

    @api.model
    def za_lote_editar(self, linea_id, texto):
        """La persona cambia el mensaje de este cliente antes de aprobar. Pasa por la guardia de salida como todo lo que
        sale (si le quita algo, se guarda ya limpio y se le avisa). Devuelve ``{linea, lote, avisos}``."""
        usuario = self._za_quien(permitir_agente=False)
        if not isinstance(texto, str):
            raise UserError(self.env._('El mensaje tiene que ser texto.'))
        texto = '\n'.join(linea.rstrip() for linea in texto.strip().splitlines()).strip()
        if not texto:
            raise UserError(self.env._('Escribe el mensaje antes de guardarlo.'))
        limpio, causa = RR_IA.texto_de_ia_valido(texto, MAX_TEXTO_EDITADO)
        if causa == 'confirmar':
            raise UserError(self.env._('El mensaje dice «[CONFIRMAR…]»: completa eso antes de guardarlo.'))
        if causa == 'llaves':
            raise UserError(self.env._('Hay una llave { o } en el mensaje: quítala antes de guardarlo.'))
        if causa == 'largo':
            raise UserError(self.env._('El mensaje es muy largo (máximo %s letras).', MAX_TEXTO_EDITADO))
        linea, lote = self._za_linea_del_borrador(linea_id, usuario, bloquear=True)
        caso = linea.caso_id.sudo()
        guardia = self.env['dcasa.sofia.redaccion']._ia_guardia(
            limpio, Q.CANAL_QR, precios_ok=caso._precios_permitidos_en(limpio), permitir_quitado=True,
            zona=(caso.conversacion_id.sudo() or self.env['dcasa.conversacion'])._za_llave_zona(caso))
        if guardia['causa']:
            raise UserError(self.env._('La guardia de salida no dejó pasar el mensaje o no contestó. No se guardó: '
                                       'inténtalo en unos minutos.'))
        if len(guardia['texto']) > Q.MAX_PRIMER_MENSAJE:
            raise UserError(self.env._('El mensaje es muy largo (máximo %s letras).', MAX_TEXTO_EDITADO))
        linea.write({'texto': guardia['texto'], 'texto_de': 'persona', 'ia_pendiente': False, 'ia_nota': False})
        self.env['dcasa.za.evento']._anotar(
            linea.caso_id, 'masivo', self.env['dcasa.conversacion']._za_canal_de(usuario),
            self.env._('%s editó el mensaje de este cliente en el envío masivo.', usuario.name), usuario,
            datos={'lote_id': lote.id, 'linea_id': linea.id, 'quitado': guardia['quitado'] or None})
        avisos = list(guardia['avisos'])
        if guardia['quitado']:
            avisos.insert(0, self.env._('La guardia de salida quitó algo del mensaje: míralo antes de aprobar.'))
        return {'linea': linea._como_dict(), 'lote': self._za_lote_como_dict(lote, usuario), 'avisos': avisos}
