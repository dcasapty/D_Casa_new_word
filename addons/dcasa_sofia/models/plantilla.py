"""Los mensajes que Sofía propone, escritos con la voz de D'CASA y editables por Gerencia.

Sofía no inventa nada: arma cada mensaje con una de estas plantillas y los datos que Odoo ya sabe (el nombre de pila si
la ficha trae uno de verdad, lo que le interesó, el número de su cotización y hasta cuándo vale). No llevan precios ni
cifras del programa Socios: eso lo confirma la vendedora con las reglas vigentes.
"""
from odoo import api, fields, models
from odoo.exceptions import ValidationError

from . import reglas as R

CLAVES = [
    ('seguimiento_cotizacion', 'Seguimiento: tiene una cotización'),
    ('seguimiento_cuando', 'Seguimiento: dijo para cuándo lo quiere'),
    ('seguimiento_interes', 'Seguimiento: le interesó algo'),
    ('cotizacion_por_vencer', 'Su cotización vence'),
    ('pedir_datos', 'Pedir sus datos (mensaje solo)'),
    ('posdata_datos', 'Pedir sus datos (al final de un seguimiento)'),
    # El WhatsApp de seguimiento (el número del QR), pasadas las 24 horas de Meta: el primer mensaje desde un número que
    # el cliente no conoce dice quién escribe y por qué desde ahí, y no insiste (decisión de la dueña, 2026-12-02).
    ('seguir_qr_cotizacion', 'WhatsApp de seguimiento: tiene una cotización'),
    ('seguir_qr_apartado', 'WhatsApp de seguimiento: tiene un apartado'),
    ('seguir_qr_interes', 'WhatsApp de seguimiento: le interesó algo'),
]
MAX_TEXTO = 1500


class SofiaPlantilla(models.Model):
    _name = 'dcasa.sofia.plantilla'
    _description = 'Mensaje que propone Sofía'
    _order = 'id'
    _rec_name = 'clave'

    clave = fields.Selection(
        CLAVES, 'Para qué', required=True, readonly=True,
        help='Es el texto de respaldo: Sofía escribe cada mensaje con IA mirando la conversación del cliente, y este '
             'texto sale solo cuando la IA no está, no contesta o su texto no sirve.')
    texto = fields.Text(
        'Mensaje', required=True,
        help='Puedes usar: {nombre} (su nombre de pila, si su ficha lo tiene), {vendedora} (quien lo envía), '
             '{interes} (lo que le interesó), {cotizacion} (número), {vence} (hasta cuándo vale; en un apartado, '
             'hasta cuándo se le guarda), {para_cuando} (lo que dijo), {que_falta} (los datos que faltan) y '
             '{apartado} (el número del pedido apartado). Escríbelas tal cual (en minúsculas y sin tildes). Cada '
             'mensaje acepta solo las que ahí siempre tienen dato; al guardar se te dice cuáles. Sin precios ni '
             'cifras.')

    _clave_unica = models.Constraint('UNIQUE(clave)', 'Ya hay un mensaje para eso.')

    @api.constrains('texto')
    def _check_texto(self):
        for plantilla in self:
            # Lo que este mensaje puede llevar: solo lo que ahí siempre tiene con qué llenarse, escrito tal cual. Una
            # clave mal escrita («{Nombre}», «{cotización}») le llegaría al cliente con todo y llaves.
            desconocidas = R.claves_desconocidas(plantilla.texto, plantilla.clave)
            if desconocidas:
                raise ValidationError(self.env._(
                    'Sofía no sabe llenar %(claves)s en este mensaje. Aquí puedes usar solo: %(validas)s (tal cual, '
                    'en minúsculas y sin tildes).',
                    claves=', '.join(f'{{{c}}}' for c in desconocidas),
                    validas=', '.join(f'{{{c}}}' for c in R.CLAVES_POR_PLANTILLA.get(
                        plantilla.clave, R.CLAVES_DE_PLANTILLA))))
            if R.llaves_sueltas(plantilla.texto):
                raise ValidationError(self.env._(
                    'Hay una llave { o } suelta en el mensaje: cada dato va entre las dos, como {nombre}.'))
            if len(plantilla.texto or '') > MAX_TEXTO:
                raise ValidationError(self.env._('El mensaje es muy largo (máximo %s letras).', MAX_TEXTO))

    @api.model
    def _textos(self):
        """``{clave: texto}`` de todas las plantillas (con sudo: las lee el motor y la pantalla)."""
        return {p.clave: p.texto for p in self.sudo().search([])}
