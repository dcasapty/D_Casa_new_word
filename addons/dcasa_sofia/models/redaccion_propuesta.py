"""Los mensajes de las propuestas de Sofía los redacta la IA; la plantilla es el respaldo.

Una propuesta que lleva mensaje (seguimiento de cotización, cuándo lo quiere, interés, cotización por vencer, seguir por
el WhatsApp de seguimiento) nace con el texto de su plantilla (``motor.py::_texto``: rápido y garantizado). Aquí está el
segundo paso (lo común está en ``redaccion.py``):

* un cron corto (``_cron_redactar_con_ia``), en tandas pequeñas y con tiempo máximo, le pide a Juan
  (``sugerir_versiones``, la versión «medio», SIN la llave ``zona``) el mensaje de cada propuesta leyendo los últimos
  mensajes de ese cliente y lo que le interesó, y guarda el texto en la propuesta (``texto_ia``, ``texto_de='ia'``);
* ``_texto`` prefiere el de la IA si existe (lo firma por código con quien lo envía); si no, la plantilla. La posdata de
  datos y la frase de baja del primer mensaje por el QR se siguen agregando por código al final: no las inventa la IA;
* si la IA no está, no contesta, el cliente no tiene mensajes que leer, el texto trae un ``[CONFIRMAR…]`` o una llave
sin llenar o no pasa la guardia de salida, queda la plantilla y la propuesta dice por qué (``ia_nota``);
* no se vuelve a redactar lo ya redactado salvo «Redactar de nuevo» (``dcasa.sofia.redactar_propuesta``).

Lo que NO se redacta: «pedir datos» (su mensaje es una petición exacta de campos y se queda con la plantilla), las
propuestas de la cola de la Zona de Ataque (ahí los mensajes se redactan desde su envío masivo) y los clientes que ya
están en la Zona (su chat quedó congelado para la vendedora: la IA no lo lee). Una vendedora nunca recibe contexto de
otra: cada propuesta se lee con el chat de SU cliente.
"""
import logging

from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.tools import SQL

from . import redaccion as RR
from . import reglas as R
from .motor import nombre_de_pila
from .propuesta import TIPOS_CON_IA

_logger = logging.getLogger(__name__)

TEXTOS_DE = [('plantilla', 'Plantilla'), ('ia', 'Escrito por IA')]
# Lo que cabe: el primer mensaje por el QR lleva siempre la frase de baja.
LARGO_MAXIMO = 900


class SofiaPropuestaRedaccion(models.Model):
    _inherit = 'dcasa.sofia.propuesta'

    texto_ia = fields.Text('Mensaje que redactó la IA', readonly=True)
    texto_de = fields.Selection(TEXTOS_DE, 'De dónde sale el mensaje', required=True, readonly=True,
                                default='plantilla',
                                help='«Escrito por IA»: lo redactó Juan leyendo la conversación del cliente. '
                                     '«Plantilla»: el texto de respaldo de siempre.')
    ia_para = fields.Char('Plantilla para la que se le pidió a la IA', readonly=True, index=True,
                          help='Vacío: la IA todavía no lo ha intentado. Si la propuesta cambia de plantilla, se '
                               'vuelve a pedir.')
    ia_intentos = fields.Integer('Veces que se le pidió a la IA', readonly=True, default=0)
    ia_nota = fields.Char('Por qué quedó la plantilla', readonly=True)
    ia_modelo = fields.Char('Modelo de IA', readonly=True)

    def write(self, vals):
        # Si Sofía la pone al día con OTRA plantilla, el texto de la IA ya no es de ese mensaje: se vuelve a pedir.
        if 'plantilla' in vals and 'ia_para' not in vals:
            cambian = self.filtered(lambda p: p.ia_para and p.plantilla != vals['plantilla'])
            if cambian:
                super(SofiaPropuestaRedaccion, cambian).write({
                    **vals, 'ia_para': False, 'texto_de': 'plantilla', 'texto_ia': False, 'ia_intentos': 0,
                    'ia_nota': False})
                return super(SofiaPropuestaRedaccion, self - cambian).write(vals) if self - cambian else True
        return super().write(vals)

    def _texto_es_de_ia(self):
        """¿El mensaje que se muestra es el de la IA? Solo si es de esta plantilla (la propuesta no cambió de
        mensaje)."""
        self.ensure_one()
        return bool(self.texto_de == 'ia' and self.texto_ia and self.ia_para == self.plantilla
                    and self.tipo in TIPOS_CON_IA)

    # ------------------------------------------------------------------
    # Lo que la IA necesita saber
    # ------------------------------------------------------------------

    def _ia_conversacion(self):
        """La conversación de la que la IA puede leer (vacía si no se puede: el chat de un cliente que ya está en la
        Zona de Ataque quedó congelado para la vendedora y no se le pasa a la IA)."""
        self.ensure_one()
        conv = self.sudo().conversacion_id
        if not conv:
            return conv
        if 'dcasa_za_caso_id' in conv._fields and conv.dcasa_za_caso_id:
            return conv.browse()
        return conv

    def _ia_interes(self, firma):
        """Lo que le interesó, sin precios: lo mismo que la plantilla llena (su producto, su cotización, para cuándo lo
        quiere) más quién lo escribe y qué mensaje es."""
        self.ensure_one()
        valores = (self.datos or {}).get('valores') or {}
        partes = []
        if firma:
            partes.append(self.env._('Escribe %s, de D\'CASA.', firma))
        if self.tipo == 'vence':
            partes.append(self.env._('Su cotización está por vencer.'))
        elif self.tipo == 'seguir_qr':
            partes.append(self.env._('Es el primer mensaje desde otro número (WhatsApp de seguimiento): preséntate y '
                                     'di por qué le escribes, sin presionar.'))
        if valores.get('interes'):
            partes.append(self.env._('Le interesó: %s.', valores['interes']))
        if valores.get('cotizacion'):
            partes.append(self.env._('Su cotización: %s.', valores['cotizacion']) if not valores.get('vence')
                          else self.env._('Su cotización: %(c)s, vence el %(v)s.', c=valores['cotizacion'],
                                          v=valores['vence']))
        if valores.get('apartado'):
            partes.append(self.env._('Tiene apartado el pedido %s.', valores['apartado']))
        if valores.get('para_cuando'):
            partes.append(self.env._('Dijo que lo quiere %s.', valores['para_cuando']))
        return RR.interes_corto(*partes)

    def _ia_se_puede_redactar(self, a_mano=False):
        """¿Esta propuesta acepta un texto nuevo de la IA ahora?"""
        self.ensure_one()
        p = self.sudo()
        if p.estado != 'pendiente' or p.cola != 'ventas' or p.tipo not in TIPOS_CON_IA or not p.plantilla:
            return False
        if not p._ia_conversacion():
            return False
        return a_mano or not p.ia_para

    def _ia_pedir_texto(self):
        """``{ok, texto, causa, modelo}``: le pide a Juan el mensaje de esta propuesta (sin la llave ``zona``: es el
        de una vendedora) y lo pasa por las reglas y la guardia. Lee mucho y no escribe nada."""
        self.ensure_one()
        p = self.sudo()
        conv = p._ia_conversacion()
        partner = p.partner_id or conv.partner_id
        firma = nombre_de_pila(p.usuario_id)
        Red = self.env['dcasa.sofia.redaccion']
        resultado = Red._ia_pedir(
            conv.id, conv.canal, conv.id_externo, conv._mensajes_para_sugerir(), R.primer_nombre(partner.name),
            RR.interes_corto(p._ia_interes(firma), conv._interes_para_sugerir()),
            sorted(set(conv.etiqueta_ids.mapped('name'))), largo_maximo=LARGO_MAXIMO)
        if not resultado['ok']:
            return resultado
        guardia = Red._ia_guardia(resultado['texto'], conv.canal)
        if guardia['causa']:
            return {**resultado, 'ok': False, 'texto': '', 'causa': guardia['causa']}
        return {**resultado, 'texto': guardia['texto']}

    # ------------------------------------------------------------------
    # Redactar (el cron y «Redactar de nuevo»)
    # ------------------------------------------------------------------

    def _redactar_con_ia(self, a_mano=False):
        """Redacta esta propuesta con la IA. Devuelve ``{'veredicto': 'ia' | 'respaldo' | 'omitido', 'causa'}``. Si
        la IA no sirve, el mensaje NO cambia (queda la plantilla, o el de antes) y se dice por qué."""
        self.ensure_one()
        p = self.sudo()
        if not p._ia_se_puede_redactar(a_mano):
            return {'veredicto': 'omitido', 'causa': ''}
        resultado = p._ia_pedir_texto()
        # Mientras la IA escribía (hasta ~1 minuto) alguien pudo resolver o tocar la propuesta: se mira otra vez.
        p.invalidate_recordset()
        self.env.cr.execute(SQL('SELECT id FROM dcasa_sofia_propuesta WHERE id = %s FOR UPDATE SKIP LOCKED', p.id))
        if not self.env.cr.fetchone():
            return {'veredicto': 'omitido', 'causa': ''}
        p.invalidate_recordset()
        if not p._ia_se_puede_redactar(a_mano):
            return {'veredicto': 'omitido', 'causa': ''}
        intentos = p.ia_intentos + 1
        if resultado['ok']:
            p.write({'texto_ia': resultado['texto'], 'texto_de': 'ia', 'ia_para': p.plantilla, 'ia_nota': False,
                     'ia_intentos': intentos, 'ia_modelo': resultado['modelo']})
            return {'veredicto': 'ia', 'causa': ''}
        causa = resultado['causa']
        valores = {'ia_intentos': intentos if causa not in RR.CAUSAS_QUE_PARAN else p.ia_intentos}
        if p.texto_de == 'plantilla':
            valores['ia_nota'] = RR.nota_de(causa)
        if a_mano or causa in RR.CAUSAS_DEFINITIVAS or intentos >= RR.INTENTOS_DEL_CRON:
            valores['ia_para'] = p.plantilla
        p.write(valores)
        return {'veredicto': 'respaldo', 'causa': causa}

    @api.model
    def _cron_redactar_con_ia(self):
        """Cada pocos minutos: la IA redacta, de a pocas, las propuestas pendientes que todavía tienen su plantilla (las
        más urgentes primero). Devuelve ``{'ia', 'respaldo', 'omitidos', 'paro'}``."""
        Red = self.env['dcasa.sofia.redaccion']
        listo, causa = Red._ia_listo()
        vacio = {'ia': 0, 'respaldo': 0, 'omitidos': 0, 'paro': ''}
        if not listo:
            return {**vacio, 'paro': causa}
        propuestas = self.sudo().search([
            ('estado', '=', 'pendiente'), ('cola', '=', 'ventas'), ('tipo', 'in', sorted(TIPOS_CON_IA)),
            ('plantilla', '!=', False), ('ia_para', '=', False), ('ia_intentos', '<', RR.INTENTOS_DEL_CRON)],
            order='prioridad desc, id', limit=RR.RENGLONES_POR_CORRIDA * 3)
        # Sin chat que leer (o el de la Zona) no hay a qué pedirle nada: se deja con su plantilla y se dice por qué.
        for propuesta in propuestas.filtered(lambda p: not p._ia_conversacion()):
            propuesta.write({'ia_para': propuesta.plantilla, 'ia_nota': RR.nota_de('sin_cliente')})
        propuestas = propuestas.filtered(lambda p: not p.ia_para)
        if not propuestas:
            return vacio
        return Red._ia_corrida(propuestas, lambda propuesta: propuesta._redactar_con_ia())


class SofiaRedactarPropuesta(models.AbstractModel):
    _inherit = 'dcasa.sofia'

    @api.model
    def redactar_propuesta(self, propuesta_id):
        """«Redactar de nuevo» (con IA): Juan escribe otra vez el mensaje de esta propuesta. Quien la ve (la
        vendedora de la propuesta o Gerencia). Devuelve ``{ok, causa, aviso, mensaje, texto_de, texto_de_nombre}``:
        con ``ok=False`` el mensaje no cambió y ``aviso`` dice por qué (nunca se inventa un texto). No envía nada."""
        self._exigir_vendedora()
        propuesta = self._propuesta(propuesta_id)
        if propuesta.cola != 'ventas':
            raise UserError(self.env._('Esta propuesta es de la Zona de Ataque: ahí el mensaje se redacta desde el '
                                       'envío masivo.'))
        if propuesta.tipo not in TIPOS_CON_IA or not propuesta.plantilla:
            raise UserError(self.env._('Esta propuesta no lleva un mensaje que la IA pueda redactar.'))
        if not propuesta.sudo()._ia_conversacion():
            raise UserError(self.env._('No hay una conversación con este cliente que la IA pueda leer.'))
        if propuesta.sudo().ia_intentos >= RR.MAX_INTENTOS_POR_MENSAJE:
            raise UserError(self.env._('Ya se le pidió muchas veces a la IA este mensaje. Escríbelo tú (botón '
                                       'Editar).'))
        listo, causa = self.env['dcasa.sofia.redaccion']._ia_listo()
        resultado = propuesta._redactar_con_ia(a_mano=True) if listo else {'veredicto': 'respaldo', 'causa': causa}
        propuesta.invalidate_recordset()
        ok = resultado['veredicto'] == 'ia'
        fila = self._fila(propuesta, self.env['dcasa.sofia.plantilla']._textos(), fields.Datetime.now())
        return {'ok': ok, 'causa': None if ok else resultado['causa'],
                'aviso': '' if ok else self.env._('La IA no pudo redactarlo: %s Queda el mensaje que ya tenía.',
                                                  RR.nota_de(resultado['causa'])),
                'mensaje': fila['mensaje'], 'texto_de': fila['texto_de'], 'texto_de_nombre': fila['texto_de_nombre']}

