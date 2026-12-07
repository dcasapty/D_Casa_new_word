"""Los textos del envío masivo de la Zona de Ataque: con el nombre del cliente y su producto, en la voz de D'CASA.

Mismas reglas que las plantillas de Sofía (``dcasa_sofia/models/plantilla.py``): solo se aceptan las claves que ahí
siempre tienen con qué llenarse (una clave mal escrita le llegaría al cliente con todo y llaves), sin llaves sueltas
y con un largo máximo. Además, por la regla de marca: sin precios ni cifras (los montos los confirma la cotización de
Odoo) y sin «remate» ni «¡corre!». Son el RESPALDO: cada mensaje del envío masivo lo redacta la IA
(``lote_redaccion.py``) y estos textos salen solo cuando la IA no está o no sirve. Gerencia los edita; la persona de
la Zona ve en la vista previa cuál salió en cada cliente.
"""
import re

from odoo import api, fields, models
from odoo.addons.dcasa_sofia.models import reglas as RS
from odoo.exceptions import ValidationError

CLAVES = [
    ('masivo_interes', 'Envío masivo: le interesó algo'),
    ('masivo_cotizacion', 'Envío masivo: tiene una cotización'),
    ('masivo_apartado', 'Envío masivo: tiene un apartado o un carrito'),
]
_SIEMPRE = ('nombre', 'firma', 'producto')
# Y en cada mensaje, solo las que ahí SIEMPRE tienen con qué llenarse. ``nombre`` puede faltar: el saludo se arregla
# solo.
CLAVES_POR_PLANTILLA = {
    'masivo_interes': _SIEMPRE,
    'masivo_cotizacion': (*_SIEMPRE, 'cotizacion'),
    'masivo_apartado': (*_SIEMPRE, 'apartado', 'vence'),
}
MAX_TEXTO = 1000
_ENTRE_LLAVES = re.compile(r'\{([^{}]*)\}')
# Palabras que la marca no usa nunca (la guardia de salida también las quita; aquí ni se guardan).
_PROHIBIDAS = re.compile(r'(?<!\w)(?:remate|remates|rematado|corre|corra)(?!\w)', re.IGNORECASE)
# Un monto en el nombre de un producto (no un modelo como «6220»): no se le dice al cliente.
_DINERO = re.compile(r'\$|\bb/\.|\busd\b|d[oó]lar|balboa', re.IGNORECASE)
PRODUCTO_POR_DEFECTO = 'nuestros muebles'


def claves_desconocidas(texto, plantilla):
    """Lo que el texto trae entre llaves y esa plantilla no sabe llenar."""
    permitidas = CLAVES_POR_PLANTILLA.get(plantilla, ())
    return sorted({dentro for dentro in _ENTRE_LLAVES.findall(texto or '') if dentro not in permitidas})


def firma_para_el_texto(vendedora_nombre, firma_de_la_zona):
    """«Hillary de D'CASA»; sin vendedora de origen, «del equipo de D'CASA» («soy del equipo de D'CASA»)."""
    return f'{firma_de_la_zona} de D\'CASA' if vendedora_nombre else "del equipo de D'CASA"


def producto_de(nombres_de_lineas, respaldo=''):
    """Lo que le interesó, para decírselo tal cual: el primer producto de su cotización (y «y N más» si hay otros). Los
    nombres son los del catálogo (ya en formato título, con su modelo si lo tienen): nunca llevan un monto. Lo que no
    viene del catálogo (``respaldo``: lo que dijo el cliente) pasa por el filtro de Sofía (sin montos ni cifras). Si no
    hay nada que decir, «nuestros muebles»."""
    limpios = [' '.join(str(n or '').split()) for n in nombres_de_lineas if n]
    limpios = [n for n in limpios if not _DINERO.search(n)]
    if limpios:
        if len(limpios) == 1:
            return limpios[0]
        return f'{limpios[0]} y otro producto' if len(limpios) == 2 else f'{limpios[0]} y {len(limpios) - 1} más'
    return RS.interes_seguro(respaldo) or PRODUCTO_POR_DEFECTO


class ZaPlantilla(models.Model):
    _name = 'dcasa.za.plantilla'
    _description = 'Mensaje del envío masivo de la Zona de Ataque'
    _order = 'id'
    _rec_name = 'clave'

    clave = fields.Selection(
        CLAVES, 'Para qué', required=True, readonly=True,
        help='Es el texto de respaldo: cada mensaje del envío masivo lo escribe la IA mirando la conversación del '
             'cliente, y este texto sale solo cuando la IA no está, no contesta o su texto no sirve.')
    texto = fields.Text(
        'Mensaje', required=True,
        help='Puedes usar: {nombre} (su nombre de pila, si su ficha lo tiene), {firma} (quién escribe: «Hillary de '
             "D'CASA», con el nombre de la vendedora que lo tenía, o «del equipo de D'CASA»), {producto} (lo que le "
             'interesó), {cotizacion} (número) y, en el apartado, {apartado} (el pedido) y {vence} (hasta cuándo se '
             'le guarda). Escríbelas tal cual (en minúsculas y sin tildes). Cada mensaje acepta solo las que ahí '
             'siempre tienen dato; al guardar se te dice cuáles. Sin precios ni cifras. Al final siempre sale la '
             'frase para darse de baja.')

    _clave_unica = models.Constraint('UNIQUE(clave)', 'Ya hay un mensaje para eso.')

    @api.constrains('texto')
    def _check_texto(self):
        for plantilla in self:
            texto = plantilla.texto or ''
            desconocidas = claves_desconocidas(texto, plantilla.clave)
            if desconocidas:
                raise ValidationError(self.env._(
                    'No se sabe llenar %(claves)s en este mensaje. Aquí puedes usar solo: %(validas)s (tal cual, en '
                    'minúsculas y sin tildes).', claves=', '.join(f'{{{c}}}' for c in desconocidas),
                    validas=', '.join(f'{{{c}}}' for c in CLAVES_POR_PLANTILLA.get(plantilla.clave, ()))))
            if RS.llaves_sueltas(texto):
                raise ValidationError(self.env._(
                    'Hay una llave { o } suelta en el mensaje: cada dato va entre las dos, como {nombre}.'))
            if len(texto) > MAX_TEXTO:
                raise ValidationError(self.env._('El mensaje es muy largo (máximo %s letras).', MAX_TEXTO))
            fijo = _ENTRE_LLAVES.sub('', texto)
            if RS.sin_montos(fijo) != ' '.join(fijo.split()):
                raise ValidationError(self.env._(
                    'Los mensajes no llevan precios ni cifras: los montos los confirma la cotización de Odoo.'))
            if _PROHIBIDAS.search(fijo):
                raise ValidationError(self.env._(
                    'Aquí no se escribe «remate» ni «corre»: la voz de D\'CASA no presiona.'))

    @api.private
    @api.model
    def _textos(self):
        """``{clave: texto}`` de todas las plantillas (con sudo: lo lee el armado del envío masivo)."""
        return {p.clave: p.texto for p in self.sudo().search([])}

    @api.private
    @api.model
    def _armar(self, clave, valores, textos=None):
        """El mensaje con sus datos puestos (lo que falta queda vacío y se arreglan los espacios). Vacío si no hay
        plantilla o si quedó una llave sin llenar: así nunca se le manda a un cliente «Hola {nombre}»."""
        textos = textos if textos is not None else self._textos()
        texto = RS.rellenar(textos.get(clave, ''), valores)
        return '' if not texto or RS.tiene_llaves(texto) else texto

    @api.private
    @api.model
    def _clave_para(self, tiene_cotizacion, tiene_apartado):
        """Qué mensaje le toca a un caso: con apartado o carrito, con cotización, o por lo que le interesó."""
        if tiene_apartado:
            return 'masivo_apartado'
        return 'masivo_cotizacion' if tiene_cotizacion else 'masivo_interes'
