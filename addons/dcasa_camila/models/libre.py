"""El **correo libre** y el recordatorio de **«tus puntos»** (pedido de la dueña, 2026-12-03; docs/CAMILA.md §1e).

«Para estos simplemente queremos colocar una imagen y texto: una forma súper libre, correos con nuestro branding.»

No es otra tubería: es la MISMA campaña de Camila (``dcasa.camila.campana`` con ``tipo`` = ``libre`` o ``puntos``), con
el mismo permiso del cliente, la misma baja, el mismo tope de 15 días por cliente, la misma vista previa, la misma
prueba y la misma aprobación de una persona; sale por el mismo *broadcast* de Resend. Lo que cambia es lo que lleva:

* **Una imagen** (opcional), ya convertida a JPEG de hasta 1,200 px (``_imagen_lista``), guardada como adjunto (en
  producción, en R2) y servida por ``/dcasa/img/camila/<id>/foto.jpg?v=<versión>`` (pública, con su versión: el borde
  la guarda; con otra versión contesta 404). Sin descripción (``imagen_alt``) el correo no sale.
* **Un título** (opcional) y **el texto** que escribe la persona: texto sencillo que ``texto_libre`` vuelve HTML seguro
  (cada letra escapada; solo párrafos, negrita y enlaces a la web de D'CASA). La IA NO escribe nada aquí.
* **Un botón** (opcional): «Escríbenos por WhatsApp» (de fábrica) o un enlace a una página de la web de D'CASA.
* **Los datos de cada persona** (``{nombre}``, ``{puntos}``, ``{equivale}``, ``{puntos_que_puedes_usar}``): salen de la
  ficha y del LIBRO de Socios al momento de enviar (el saldo es la suma del libro; no hay columna de saldo) con las
  reglas de ``puntos.json`` leídas con su cargador (nunca una cifra escrita aquí). A quien le falta un dato NO le llega
  (queda en «quedan fuera», con el motivo): nunca sale «Hola None» ni «tienes 0 puntos». Para el nombre se puede
  escoger un respaldo (``nombre_si_falta``).
* **Cómo llegan a cada correo**: el *broadcast* de Resend manda el mismo HTML a todos; lo que cambia por persona son
  las *contact properties* de Resend (``{{{contact.dcasa_puntos}}}``). Antes de crear el *broadcast*, Camila sube a
  cada destinatario sus valores (``_subir_datos``) y anota la huella de lo que subió (``dcasa.camila.dato``): si no
  están TODOS, no sale. La vista previa y «Enviarme una prueba» llevan datos de ejemplo, y lo dicen.
* **«Tus puntos»** es un correo libre con una placa azul arriba del texto con los puntos que cada quien puede USAR hoy
  (y cuánto valen, si ``puntos.json`` trae la equivalencia) y el público «Socios con puntos para un premio»: solo a
  quien ya puede usar el mínimo para canjear. Nunca se le dice «equivalen a $2.50 en premios» a quien no puede pedir
  ninguno (revisión 2026-12-04). Y cualquier correo con datos de puntos solo sale a quien verificó su correo: un correo
  mal tecleado en el mostrador no le filtra el saldo a un extraño.
"""
import base64
import binascii
import hashlib
import io
import json
import logging
import re
from urllib.parse import urlsplit, urlunsplit

from markupsafe import Markup
from PIL import Image, ImageOps

from odoo import api, fields, models
from odoo.addons.dcasa_correo.models.correo import correo_valido
from odoo.addons.dcasa_socios.models import reglas as SR
from odoo.exceptions import UserError

from . import reglas as R
from . import resend_campanas as RC
from . import texto_libre as T
from .campana import LIBRES

_logger = logging.getLogger(__name__)

ANCHO_IMAGEN = 1200             # el correo mide 600 px: el doble, para pantallas de mucha definición
ANCHO_EN_EL_CORREO = 600
CALIDAD_IMAGEN = 85
MAX_IMAGEN_BYTES = 8 * 1024 * 1024
# Tope técnico (revisión 2026-12-04): un PNG de 190 KB de 7,000 x 7,000 con transparencia llegaba a ~410 MB de RAM y el
# contenedor tiene 1 GiB. 16 millones de píxeles (4,000 x 4,000) sobra para un correo de 600 px de ancho.
MAX_IMAGEN_PIXELES = 16_000_000
MIN_IMAGEN_ANCHO = 200
FORMATOS_IMAGEN = ('JPEG', 'PNG', 'WEBP', 'GIF', 'MPO')
MAX_DATOS_AL_ENVIAR = 250       # a cuántos se les suben sus datos en un clic «Enviar» (el resto, al tocar otra vez)
# Los datos de cada persona en Resend (contact properties; solo letras, cifras y «_»).
PROPIEDADES = {'nombre': 'dcasa_nombre', 'puntos': 'dcasa_puntos', 'equivale': 'dcasa_equivale',
               'puntos_que_puedes_usar': 'dcasa_puntos_usar'}
# Los datos de ejemplo de la vista previa y de la prueba (lo que vale se calcula con ``puntos.json``).
EJEMPLO_NOMBRE = 'Ana'
EJEMPLO_PUNTOS = 1250
# Un nombre de pila que se puede poner en un saludo: solo letras (con guion o apóstrofo adentro).
_NOMBRE = re.compile(r"[^\W\d_]{2,}(?:[-'’][^\W\d_]+)*")
_PARTES_DEL_NOMBRE = re.compile(r"([-'’])")
NO_SON_NOMBRES = frozenset({
    'sr', 'sra', 'srta', 'srita', 'dr', 'dra', 'lic', 'licda', 'ing', 'arq', 'prof', 'don', 'dona', 'senor',
    'senora', 'senorita', 'cliente', 'clienta', 'socio', 'socia', 'contacto', 'prueba', 'sin', 'nombre', 'no',
    'desconocido', 'desconocida', 'anonimo', 'anonima', 'varios', 'publico', 'consumidor', 'empresa', 'de', 'del',
    'la', 'el', 'los', 'las'})
_RESPALDO = re.compile(r"[^\W\d_]+(?: [^\W\d_]+)?")
_DIRECCION = re.compile(r"[A-Za-z0-9:/?#@!$&*+,;=%._~-]+")
# El texto de fábrica de «tus puntos»: sin ninguna cifra (las pone el libro de Socios) y sin prometer nada.
PUNTOS_DE_FABRICA = {
    'asunto': "Tus puntos en D'CASA",
    'preencabezado': 'Mira cuántos puntos puedes usar.',
    'titulo': 'Tus puntos',
    'texto': "Hola {nombre}:\n\nTe contamos cuántos puntos puedes usar hoy en Socios D'CASA.\n\nSi quieres saber cómo "
             'usarlos en un premio, escríbenos y te ayudamos.',
}


def _sha(texto):
    return hashlib.sha256((texto or '').encode('utf-8')).hexdigest()


def a_jpeg(crudo):
    """``(jpeg, ancho, alto)`` de una imagen subida: derecha (la orientación de la cámara del celular aplicada), de
    hasta ``ANCHO_IMAGEN`` px de ancho (nunca se agranda), sin transparencia (sobre blanco) y sin los datos de la
    cámara. ``ValueError`` si no es una imagen que se pueda usar."""
    with Image.open(io.BytesIO(crudo)) as original:
        if original.format not in FORMATOS_IMAGEN:
            raise ValueError('formato')
        if original.width * original.height > MAX_IMAGEN_PIXELES:
            raise ValueError('grande')
        original.load()
        imagen = ImageOps.exif_transpose(original) or original
        if imagen.width < MIN_IMAGEN_ANCHO:
            raise ValueError('chica')
        if imagen.width > ANCHO_IMAGEN:
            alto = max(1, round(imagen.height * ANCHO_IMAGEN / imagen.width))
            imagen = imagen.resize((ANCHO_IMAGEN, alto), Image.LANCZOS)
        if imagen.mode in ('RGBA', 'LA', 'PA') or (imagen.mode == 'P' and 'transparency' in imagen.info):
            rgba = imagen.convert('RGBA')
            fondo = Image.new('RGB', rgba.size, (255, 255, 255))
            fondo.paste(rgba, mask=rgba.getchannel('A'))
            imagen = fondo
        else:
            imagen = imagen.convert('RGB')
        salida = io.BytesIO()
        imagen.save(salida, format='JPEG', quality=CALIDAD_IMAGEN, optimize=True, progressive=True)
        return salida.getvalue(), imagen.width, imagen.height


class DcasaCamila(models.AbstractModel):
    _inherit = 'dcasa.camila'

    # ------------------------------------------------------------------
    # Qué es y qué reglas de puntos hay
    # ------------------------------------------------------------------

    @api.model
    def _es_libre(self, campana):
        return bool(campana) and campana.tipo in LIBRES

    @api.model
    def _reglas_de_puntos(self):
        """``puntos.json`` con el cargador de Socios: la única fuente de las cifras del programa."""
        return SR.cargar_reglas()

    @api.model
    def _minimo_para_premio(self):
        """El saldo mínimo para canjear (``canje.saldoMinimoParaCanjear``), o ``None`` si allí no hay una cifra (un
        ``null`` o «PENDIENTE» no se rellena a ojo: sin cifra, el público «para un premio» no existe)."""
        valor = (self._reglas_de_puntos().get('canje') or {}).get('saldoMinimoParaCanjear')
        return valor if isinstance(valor, int) and not isinstance(valor, bool) and valor > 0 else None

    @api.model
    def _hay_equivalencia(self):
        """¿``puntos.json`` dice cuántos puntos vale un dólar al canjear? Sin eso no se dice cuánto valen."""
        try:
            SR.puntos_por_dolar_al_canjear(self._reglas_de_puntos())
        except (SR.FaltaConfigurar, KeyError, TypeError, AttributeError):
            return False
        return True

    @api.model
    def _campos_de(self, campana):
        """Los datos de cada persona que lleva ESTA campaña, en el orden de siempre. «Tus puntos» lleva siempre los
        puntos que puede USAR (la placa) y, si ``puntos.json`` trae la equivalencia, cuánto valen."""
        if not self._es_libre(campana):
            return []
        usados = set(T.campos_usados(campana.texto))
        if campana.tipo == 'puntos':
            usados.add('puntos_que_puedes_usar')
            if self._hay_equivalencia():
                usados.add('equivale')
        return [clave for clave in T.CLAVES if clave in usados]

    @api.model
    def _ejemplo(self):
        """Los datos de ejemplo de la vista previa y de la prueba: «Ana» con 1,250 puntos; lo que valen sale de
        ``puntos.json`` (sin la equivalencia, ese dato no tiene ejemplo)."""
        ejemplo = {'nombre': EJEMPLO_NOMBRE, 'puntos': SR.como_puntos(EJEMPLO_PUNTOS),
                   'puntos_que_puedes_usar': SR.como_puntos(EJEMPLO_PUNTOS)}
        if self._hay_equivalencia():
            ejemplo['equivale'] = SR.como_dolares(SR.centavos_de_puntos(EJEMPLO_PUNTOS, self._reglas_de_puntos()))
        return ejemplo

    # ------------------------------------------------------------------
    # Los datos de cada persona (de su ficha y del libro de Socios, al momento)
    # ------------------------------------------------------------------

    @api.model
    def _nombre_de_pila(self, ficha):
        """El nombre de pila para un saludo («ANA MARÍA PÉREZ» → «Ana»), o ``''`` si la ficha no tiene uno que se pueda
        usar: una empresa, un celular o un correo como nombre, un «Sr.» o «Cliente»."""
        if ficha.is_company:
            return ''
        palabra = ((ficha.name or '').split() or [''])[0].strip('.,;:')
        if not _NOMBRE.fullmatch(palabra) or R.normal(palabra) in NO_SON_NOMBRES \
                or any(R._letra_no_latina(c) for c in palabra):
            return ''
        return ''.join(parte.capitalize() for parte in _PARTES_DEL_NOMBRE.split(palabra))[:40]

    @api.model
    def _datos_de_personas(self, campana, fichas):
        """``(datos, fuera, saldos)`` para ``fichas`` = ``{correo: ficha}``:

        * ``datos``: ``{correo: {dato: texto}}`` de quienes tienen TODOS los datos que lleva el correo;
        * ``fuera``: ``{correo: motivo}`` de quienes no (``sin_puntos``, ``sin_usables``, ``sin_verificar``,
          ``sin_nombre``);
        * ``saldos``: ``{correo: puntos}`` (para decirle a quien aprueba entre cuánto y cuánto van).

        Los puntos son la suma del libro de Socios AHORA (``dcasa_saldo``, sin columna guardada) y lo que puede usar
        lo dice Socios (``_dcasa_saldo_canjeable``). Un socio suspendido o sin puntos queda fuera. Si el correo lleva
        datos de puntos, también queda fuera quien no verificó su correo (un correo mal tecleado en el mostrador no le
        filtra su saldo a un extraño). ``{equivale}``, ``{puntos_que_puedes_usar}`` y la placa de «Tus puntos» hablan de
        lo que puede USAR (no del saldo total): a quien no puede usar ninguno no le llegan, y «Tus puntos» solo va a
        quien puede usar al menos el mínimo para canjear de ``puntos.json`` (sin cifra allá, a nadie)."""
        campos = self._campos_de(campana)
        if not campos or not fichas:
            return {}, {}, {}
        con_puntos = bool(T.CAMPOS_DE_PUNTOS.intersection(campos))
        reglas = self._reglas_de_puntos() if con_puntos else None
        # «Tus puntos» solo va a quien ya puede usar el mínimo para canjear (sin cifra en puntos.json, a nadie).
        minimo = (self._minimo_para_premio() or 0) if campana.tipo == 'puntos' else None
        respaldo = T.limpiar_linea(campana.nombre_si_falta, T.MAX_SI_FALTA)
        if con_puntos:
            todas = self.env['res.partner'].sudo().browse([ficha.id for ficha in fichas.values()])
            todas.invalidate_recordset(['dcasa_saldo'])   # el libro de ahora, no lo que quedó en memoria
        datos, fuera, saldos = {}, {}, {}
        for correo, de_quien in fichas.items():
            ficha = de_quien.sudo()
            valores = {}
            if con_puntos:
                valores, saldo, motivo = self._valores_de_puntos(ficha, campos, reglas, minimo)
                if motivo:
                    fuera[correo] = motivo
                    continue
                saldos[correo] = saldo
            if 'nombre' in campos:
                nombre = self._nombre_de_pila(ficha) or respaldo
                if not nombre:
                    fuera[correo] = 'sin_nombre'
                    saldos.pop(correo, None)
                    continue
                valores['nombre'] = nombre
            datos[correo] = {campo: valores[campo] for campo in campos}
        return datos, fuera, saldos

    @api.model
    def _valores_de_puntos(self, ficha, campos, reglas, minimo):
        """``(valores, saldo, motivo)`` de los datos de puntos de UNA ficha (``motivo``: por qué queda fuera, o
        ``None``).

        ``saldo`` es lo que ve quien aprueba entre cuánto y cuánto van: el saldo, o lo que puede usar si es «Tus
        puntos» (``minimo`` no es ``None``). ``{equivale}``, ``{puntos_que_puedes_usar}`` y la placa hablan de lo que
        puede USAR."""
        saldo = ficha.dcasa_saldo
        if ficha.dcasa_socio_estado != 'activo' or saldo <= 0:
            return {}, 0, 'sin_puntos'
        if not ficha._dcasa_correo_esta_verificado():
            return {}, 0, 'sin_verificar'
        usables = ficha._dcasa_saldo_canjeable()
        con_usables = 'equivale' in campos or 'puntos_que_puedes_usar' in campos
        if (con_usables and usables <= 0) or (minimo is not None and (not minimo or usables < minimo)):
            return {}, 0, 'sin_usables'
        valores = {'puntos': SR.como_puntos(saldo)}
        if 'equivale' in campos:
            try:
                centavos = SR.centavos_de_puntos(usables, reglas)
            except (SR.FaltaConfigurar, KeyError, TypeError, ValueError):
                centavos = 0
            if centavos <= 0:
                return {}, 0, 'sin_puntos'
            valores['equivale'] = SR.como_dolares(centavos)
        if 'puntos_que_puedes_usar' in campos:
            valores['puntos_que_puedes_usar'] = SR.como_puntos(usables)
        return valores, usables if minimo is not None else saldo, None

    @api.model
    def _fichas_con_puntos(self, para_premio=False):
        """Las fichas (ids) de los socios activos con puntos (la suma de su libro es mayor que cero). Con
        ``para_premio``: los que hoy pueden usar al menos el mínimo para canjear de ``puntos.json``."""
        Partner = self.env['res.partner'].sudo()
        minimo = self._minimo_para_premio() if para_premio else 1
        if not minimo:
            return set()
        fichas = Partner.search([('parent_id', '=', False), ('dcasa_socio_estado', '=', 'activo'),
                                 ('dcasa_saldo', '>=', minimo)])
        if not para_premio:
            return set(fichas.ids)
        return {ficha.id for ficha in fichas if ficha._dcasa_saldo_canjeable() >= minimo}

    # ------------------------------------------------------------------
    # Los enlaces (solo a la web de D'CASA) y la imagen
    # ------------------------------------------------------------------

    @api.model
    def _enlace_del_sitio(self, direccion):
        """La dirección completa si ``direccion`` es una página de la web de D'CASA (``/shop``,
        ``https://dcasapty.com/mi-cuenta``); si no, ``None``. Nunca otro dominio, ni usuario y clave en la dirección,
        ni otro puerto, ni ``javascript:``."""
        direccion = (direccion or '').strip() if isinstance(direccion, str) else ''
        if not direccion or len(direccion) > T.MAX_URL or not _DIRECCION.fullmatch(direccion):
            return None
        base = urlsplit(self.env['dcasa.correo']._base())
        if not base.hostname:
            return None
        if direccion.startswith('/') and not direccion.startswith('//'):
            direccion = f'{base.scheme}://{base.netloc}{direccion}'
        try:
            partes = urlsplit(direccion)
            puerto = partes.port
        except ValueError:
            return None
        sitio = base.hostname.lower().removeprefix('www.')
        if partes.scheme.lower() not in ('https', base.scheme) or partes.username or partes.password \
                or (partes.hostname or '').lower().removeprefix('www.') != sitio or puerto not in (None, base.port):
            return None
        return urlunsplit((base.scheme, base.netloc, partes.path or '/', partes.query, partes.fragment))

    @api.model
    def _enlace_guardado(self, direccion):
        """Como se guarda el enlace del botón: solo la ruta dentro del sitio (sirve igual en otro dominio)."""
        completa = self._enlace_del_sitio(direccion)
        if not completa:
            return None
        partes = urlsplit(completa)
        return urlunsplit(('', '', partes.path or '/', partes.query, partes.fragment))

    @api.model
    def _enlace_listo(self, direccion, campana):
        """El enlace que va en el correo: de la web de D'CASA y con la marca de la campaña (UTM)."""
        completa = self._enlace_del_sitio(direccion)
        return self._con_utm(completa, campana) if completa else None

    @api.model
    def _ruta_imagen(self, campana):
        return f'/dcasa/img/camila/{campana.id}/foto.jpg?v={campana.imagen_version}' if campana.imagen_version else ''

    @api.model
    def _imagen_lista(self, datos):
        """Los valores de la imagen que subió la persona (base64, con o sin el encabezado ``data:``), ya convertida a
        JPEG. ``UserError`` en palabras sencillas si no sirve."""
        if not isinstance(datos, str) or not datos:
            raise UserError(self.env._('No llegó ninguna imagen.'))
        if datos.startswith('data:'):
            datos = datos.partition(',')[2]
        if len(datos) > MAX_IMAGEN_BYTES * 4 // 3 + 16:
            raise UserError(self.env._('La imagen pesa demasiado: máximo 8 MB.'))
        try:
            crudo = base64.b64decode(datos, validate=True)
        except (binascii.Error, ValueError):
            raise UserError(self.env._('No pude leer la imagen: prueba con otra (JPG o PNG).')) from None
        try:
            jpeg, ancho, alto = a_jpeg(crudo)
        except ValueError as error:
            motivo = error.args[0] if error.args else ''
            if motivo == 'chica':
                raise UserError(self.env._('La imagen es muy pequeña: que mida al menos %s px de ancho.',
                                           MIN_IMAGEN_ANCHO)) from None
            if motivo == 'grande':
                raise UserError(self.env._('La imagen es demasiado grande: súbela más pequeña (con 4,000 x 4,000 '
                                           'píxeles o menos).')) from None
            raise UserError(self.env._('La imagen tiene que ser JPG, PNG o WebP.')) from None
        except Exception:   # noqa: BLE001 — un archivo dañado o que no es una imagen
            raise UserError(self.env._('No pude leer la imagen: prueba con otra (JPG o PNG).')) from None
        return {'imagen': base64.b64encode(jpeg), 'imagen_version': hashlib.sha256(jpeg).hexdigest()[:16],
                'imagen_ancho': ancho, 'imagen_alto': alto}

    # ------------------------------------------------------------------
    # Crear y guardar (el texto lo escribe la persona; aquí se revisa)
    # ------------------------------------------------------------------

    @api.model
    def _limites_libre(self):
        return {'preencabezado': T.MAX_PREENCABEZADO, 'titulo': T.MAX_TITULO, 'texto': T.MAX_TEXTO,
                'boton': T.MAX_BOTON, 'alt': T.MAX_ALT, 'si_falta': T.MAX_SI_FALTA}

    @api.model
    def _textos_libres(self, cambios, errores, campana=None):
        """Los textos de un correo libre que vienen en ``cambios``, limpios y revisados (los problemas, a ``errores``).
        Todos pueden quedar vacíos en un borrador; lo que falta para enviar lo dice ``_bloqueos_del_contenido``."""
        valores = {}
        de_una_linea = (('asunto', R.MAX_ASUNTO, self.env._('El asunto')),
                        ('preencabezado', T.MAX_PREENCABEZADO, self.env._('Lo que se lee junto al asunto')),
                        ('titulo', T.MAX_TITULO, self.env._('El título')),
                        ('imagen_alt', T.MAX_ALT, self.env._('Lo que se ve en la imagen')))
        for campo, maximo, nombre in de_una_linea:
            if campo not in cambios:
                continue
            if not isinstance(cambios[campo], str):
                errores.append(self.env._('%s tiene que ser texto.', nombre))
                continue
            texto = T.limpiar_linea(cambios[campo])
            errores.extend(f'{nombre}: {problema}' for problema in T.problemas(texto, maximo, vacio=True))
            valores[campo] = texto or False
        if 'texto' in cambios:
            if not isinstance(cambios['texto'], str):
                errores.append(self.env._('El texto tiene que ser texto.'))
            else:
                texto = T.limpiar(cambios['texto'])
                errores.extend(self.env._('El texto: %s', problema) for problema in T.problemas(
                    texto, T.MAX_TEXTO, con_campos=True, enlace=self._enlace_del_sitio, vacio=True))
                valores['texto'] = texto or False
        if 'nombre_si_falta' in cambios:
            respaldo = T.limpiar_linea(cambios['nombre_si_falta']) if isinstance(cambios['nombre_si_falta'], str) \
                else None
            if respaldo is None or (respaldo and (len(respaldo) > T.MAX_SI_FALTA or not _RESPALDO.fullmatch(respaldo)
                                                  or T.problemas(respaldo, T.MAX_SI_FALTA))):
                errores.append(self.env._('«Si no sabemos su nombre»: una o dos palabras, solo letras (máximo %s).',
                                          T.MAX_SI_FALTA))
            else:
                valores['nombre_si_falta'] = respaldo or False
        # {equivale} solo existe si puntos.json dice cuántos puntos vale un dólar: no se rellena a ojo.
        texto_final = valores['texto'] if 'texto' in valores else (campana.texto if campana else '')
        if 'equivale' in T.campos_usados(texto_final) and not self._hay_equivalencia():
            errores.append(self._sin_equivalencia())
        return valores

    @api.model
    def _sin_equivalencia(self):
        return self.env._('Las reglas de puntos todavía no dicen cuántos puntos vale un dólar: quita {equivale} del '
                          'texto.')

    @api.model
    def _boton_editado(self, boton, errores):
        """``{tipo: whatsapp | enlace | ninguno, texto?, url?}`` → los valores del botón."""
        if not isinstance(boton, dict) or boton.get('tipo') not in ('whatsapp', 'enlace', 'ninguno'):
            errores.append(self.env._('No entendí el botón del correo.'))
            return {}
        if boton['tipo'] == 'whatsapp':
            return {'boton_whatsapp': True, 'boton_texto': False, 'boton_url': False}
        if boton['tipo'] == 'ninguno':
            return {'boton_whatsapp': False, 'boton_texto': False, 'boton_url': False}
        texto = T.limpiar_linea(boton.get('texto')) if isinstance(boton.get('texto'), str) else ''
        destino = self._enlace_guardado(boton.get('url'))
        problemas = T.problemas(texto, T.MAX_BOTON)
        errores.extend(self.env._('El texto del botón: %s', problema) for problema in problemas)
        if not destino:
            errores.append(self.env._("El botón solo puede llevar a una página de la web de D'CASA (por ejemplo "
                                      '/shop o /mi-cuenta/puntos).'))
        if problemas or not destino:
            return {}
        return {'boton_whatsapp': False, 'boton_texto': texto, 'boton_url': destino}

    @api.model
    def _nueva_libre(self, tipo, datos=None, de_brian=False):
        """Un borrador nuevo de correo libre (``libre``) o de «tus puntos» (``puntos``). Nunca envía.

        ``datos``: ``{asunto?, titulo?, texto?, preencabezado?, publico?}``. «Tus puntos» nace con su texto de fábrica
        (sin cifras: las pone el libro de Socios) y para los socios que ya pueden usar sus puntos en un premio; el
        correo libre nace en blanco.
        ``de_brian``: lo preparó Camila desde Brian con el texto que le dio una persona (queda anotado)."""
        if tipo not in LIBRES:
            raise UserError(self.env._('No entendí qué tipo de correo armar.'))
        datos = dict(datos or {})
        errores = []
        textos = dict(PUNTOS_DE_FABRICA) if tipo == 'puntos' else {}
        textos.update({campo: datos[campo] for campo in ('asunto', 'titulo', 'texto', 'preencabezado')
                       if datos.get(campo)})
        valores = self._textos_libres(textos, errores)
        # «Tus puntos» va a quien ya puede usar el mínimo para canjear, no a cualquiera con un punto (2026-12-04).
        publico = datos.get('publico') or ('para_premio' if tipo == 'puntos' else 'todos')
        if errores:
            raise UserError('\n'.join(errores))
        hoy = self._ahora_panama().date()
        campana = self.env['dcasa.camila.campana'].sudo().create(dict(
            valores, tipo=tipo, tema='blanco', publico=','.join(R.leer_chips(publico)),
            name=self.env._('%(que)s del %(dia)s', dia=self._fecha_texto(hoy),
                            que=self.env._('Tus puntos') if tipo == 'puntos' else self.env._('Correo libre')),
            fuente='brian' if de_brian else 'persona', armada_por=self.env.uid, precios_del=fields.Datetime.now(),
            boton_whatsapp=True, boton_web=False, enlaces_productos=False,
            nota=self.env._('Lo preparó Camila con Brian, con el texto que le dieron: revísalo palabra por palabra '
                            'antes de enviarlo.') if de_brian else False))
        self._guardar_html(campana)
        return campana

    @api.model
    def _guardar_libre(self, campana, cambios):
        """Guarda lo que la persona cambió en un correo libre: los textos, la imagen, el botón, el público y las
        redes. Todo se revisa; lo que no pasa no se guarda y se le dice por qué."""
        errores = []
        valores = self._textos_libres(cambios, errores, campana)
        if 'imagen' in cambios:
            imagen = cambios['imagen']
            if imagen in (False, None, ''):
                valores.update({'imagen': False, 'imagen_version': False, 'imagen_ancho': 0, 'imagen_alto': 0})
            elif isinstance(imagen, dict) and isinstance(imagen.get('datos'), str):
                valores.update(self._imagen_lista(imagen['datos']))
            else:
                errores.append(self.env._('No entendí la imagen.'))
        if 'boton' in cambios:
            valores.update(self._boton_editado(cambios['boton'], errores))
        if 'redes' in cambios:
            if isinstance(cambios['redes'], bool):
                valores['redes'] = cambios['redes']
            else:
                errores.append(self.env._('No entendí si van las redes sociales.'))
        valores.update(self._ajustes_editados(campana, {k: cambios[k] for k in ('publico',) if k in cambios},
                                              errores))
        if errores:
            raise UserError('\n'.join(errores))
        if valores:
            valores['editada_por'] = self.env.uid
            if any(campo in valores for campo in ('asunto', 'preencabezado', 'titulo', 'texto')):
                valores.update(fuente='persona', nota=False)   # ya lo leyó y lo cambió una persona
            campana.write(valores)
            self._guardar_html(campana)
        return campana

    # ------------------------------------------------------------------
    # Lo que falta para enviar y lo que ve la pantalla
    # ------------------------------------------------------------------

    @api.model
    def _bloqueos_del_contenido(self, campana):
        if not self._es_libre(campana):
            return super()._bloqueos_del_contenido(campana)
        salida = []
        if not (campana.asunto or '').strip():
            salida.append(self.env._('Escribe el asunto del correo.'))
        if not (campana.texto or '').strip():
            salida.append(self.env._('Escribe el texto del correo.'))
        if campana.imagen_version and not (campana.imagen_alt or '').strip():
            salida.append(self.env._('Di en pocas palabras qué se ve en la imagen (para quien no puede verla).'))
        if 'equivale' in T.campos_usados(campana.texto) and not self._hay_equivalencia():
            salida.append(self._sin_equivalencia())
        return salida

    @api.model
    def _libre_para_pantalla(self, campana):
        """Lo que la pantalla necesita de un correo libre (además de lo de toda campaña)."""
        campos = self._campos_de(campana)
        ejemplo = self._ejemplo()
        boton = 'whatsapp' if campana.boton_whatsapp else ('enlace' if campana.boton_url else 'ninguno')
        return {
            'preencabezado': campana.preencabezado or '',
            'titulo': campana.titulo or '',
            'texto': campana.texto or '',
            'imagen': {'ruta': self._ruta_imagen(campana), 'alt': campana.imagen_alt or '',
                       'ancho': campana.imagen_ancho, 'alto': campana.imagen_alto}
            if campana.imagen_version else None,
            'imagen_alt': campana.imagen_alt or '',
            'boton': {'tipo': boton, 'texto': campana.boton_texto or '', 'url': campana.boton_url or ''},
            'nombre_si_falta': campana.nombre_si_falta or '',
            # Los datos de cada persona que se pueden poner (con su ejemplo) y los que este correo ya lleva.
            'campos': [{'clave': clave, 'nombre': nombre, 'ejemplo': ejemplo.get(clave, '')}
                       for clave, nombre in T.CAMPOS if clave in ejemplo],
            'campos_usados': campos,
            'ejemplo': {clave: ejemplo[clave] for clave in campos if clave in ejemplo},
            # Las cifras que el texto promete: quien aprueba las mira una por una.
            'cifras': T.cifras('\n'.join(filter(None, [campana.asunto, campana.preencabezado, campana.titulo,
                                                       campana.texto, campana.boton_texto]))),
        }

    # ------------------------------------------------------------------
    # El HTML (el mismo marco de la marca: logo, banda azul, pie con los datos de la empresa y la baja)
    # ------------------------------------------------------------------

    @api.model
    def _valores_libre(self, campana, para_resend=False, prueba=False):
        correo = self.env['dcasa.correo'].sudo()
        enlaces = correo._enlaces()
        base = enlaces['base']
        campos = self._campos_de(campana)
        ejemplo = self._ejemplo()

        def valor(campo):
            """Lo que va en lugar de ``{campo}``: en Resend, el dato de cada contacto; en la vista previa y en la
            prueba, el ejemplo."""
            if campo not in campos:
                return None
            if para_resend:
                return Markup('{{{contact.%s}}}') % PROPIEDADES[campo]
            return ejemplo.get(campo)

        boton = None
        if campana.boton_whatsapp:
            boton = {'texto': self.env._('Escríbenos por WhatsApp'), 'clase': 'o_camila_boton_whatsapp',
                     'url': correo._whatsapp(R.texto_whatsapp(campana.id))}
        elif campana.boton_url and campana.boton_texto:
            destino = self._enlace_listo(campana.boton_url, campana)
            if destino:
                boton = {'texto': T.limpiar_linea(campana.boton_texto), 'url': destino,
                         'clase': 'o_camila_boton_enlace'}
        imagen = None
        if campana.imagen_version:
            imagen = {'url': f'{base}{self._ruta_imagen(campana)}', 'alt': T.limpiar_linea(campana.imagen_alt),
                      'ancho': min(ANCHO_EN_EL_CORREO, campana.imagen_ancho or ANCHO_EN_EL_CORREO)}
        placa = None
        if campana.tipo == 'puntos':
            # Lo que puede USAR hoy y lo que vale (no el saldo total: los puntos de misiones esperan su compra).
            placa = {'puntos': valor('puntos_que_puedes_usar'), 'equivale': valor('equivale')}
        return {
            'asunto': T.limpiar_linea(campana.asunto),
            'preencabezado': T.limpiar_linea(campana.preencabezado),
            'titulo': T.limpiar_linea(campana.titulo),
            'parrafos': T.a_html(campana.texto, enlace=lambda direccion: self._enlace_listo(direccion, campana),
                                 valor=valor),
            'imagen': imagen,
            'placa': placa,
            'boton': boton,
            'con_ejemplo': bool(campos) and not para_resend,
            'redes': self._redes() if campana.redes else [],
            'logo': enlaces['logo'],
            'base': base,
            'pie': correo._pie(self.env.company),
            'correo_empresa': correo._config()['responder_a'],
            'baja': '{{{RESEND_UNSUBSCRIBE_URL}}}' if para_resend else '#',
            'prueba': prueba,
        }

    @api.model
    def _html(self, campana, para_resend=False, prueba=False):
        if not self._es_libre(campana):
            return super()._html(campana, para_resend, prueba)
        return str(self.env['ir.qweb'].sudo()._render(
            'dcasa_camila.correo_libre', self._valores_libre(campana, para_resend, prueba), minimal_qcontext=True))

    # ------------------------------------------------------------------
    # Los datos de cada persona, a Resend (antes de crear el broadcast)
    # ------------------------------------------------------------------

    @api.model
    def _subir_datos(self, cliente, campana, segmento, destinatarios, datos):
        """Le pone a cada destinatario sus datos en Resend (las *contact properties* que el HTML lee con
        ``{{{contact.dcasa_…}}}``). Vuelve solo cuando ya están TODOS; si no, ``ErrorResend`` y no sale nada.

        * Una campaña sin datos de personas no sube nada.
        * Las propiedades se crean una sola vez en la cuenta.
        * Cada subida queda anotada con su huella (``dcasa.camila.dato``): lo ya subido no se repite y, si el dato
          cambió (sus puntos de ahora), se sube otra vez. Como mucho ``MAX_DATOS_AL_ENVIAR`` por clic: si faltan
          más, pide tocar «Enviar» otra vez (lo subido queda anotado).
        * Se lee de vuelta el primero que se subió: si Resend no guardó lo que se le mandó, no sale nada.
        * A quien no tiene sus datos calculados o no está en el segmento no se le inventa nada: no sale."""
        campos = self._campos_de(campana)
        if not campos:
            return
        sin_datos = [correo for correo in destinatarios if not datos.get(correo)]
        if sin_datos:
            raise RC.ErrorResend(self.env._('A %s clientes les falta un dato del correo: no salió nada. Vuelve a '
                                            'mirar la campaña.', len(sin_datos)))
        contactos = self._preparar_resend_para_datos(cliente, segmento, campos)
        Dato = self.env['dcasa.camila.dato'].sudo()
        anotados = {dato.correo: dato for dato in Dato.search([('campana_id', '=', campana.id)])}
        Dato.browse([dato.id for correo, dato in anotados.items() if correo not in destinatarios]).unlink()
        pendientes = []
        for correo in destinatarios:
            huella = _sha(json.dumps([campos, datos[correo]], ensure_ascii=False, sort_keys=True))
            if not anotados.get(correo) or anotados[correo].huella != huella:
                pendientes.append((correo, huella))
        ahora = fields.Datetime.now()
        subidos = []
        for correo, huella in pendientes[:MAX_DATOS_AL_ENVIAR]:
            if correo not in contactos:
                raise RC.ErrorResend(self.env._('Resend no tiene a uno de los destinatarios en el segmento: no salió. '
                                                'Toca «Enviar» otra vez.'), temporal=True)
            propiedades = {PROPIEDADES[campo]: datos[correo][campo] for campo in campos}
            cliente.poner_propiedades(contactos[correo], propiedades)
            if anotados.get(correo):
                anotados[correo].write({'huella': huella, 'subido_en': ahora})
            else:
                Dato.create({'campana_id': campana.id, 'correo': correo, 'huella': huella, 'subido_en': ahora})
            subidos.append((contactos[correo], propiedades))
        if subidos:
            self._revisar_dato_subido(cliente, *subidos[0])
        faltan = len(pendientes) - len(subidos)
        if faltan > 0:
            raise RC.ErrorResend(self.env._('Todavía faltan %s clientes por ponerles sus datos en Resend: toca '
                                            '«Enviar» otra vez en un minuto (se siguen subiendo).', faltan),
                                 temporal=True)

    @api.model
    def _preparar_resend_para_datos(self, cliente, segmento, campos):
        """Crea en Resend las propiedades que falten (una sola vez por cuenta) y devuelve ``{correo: id del
        contacto}`` de los suscritos del segmento de envío (los datos se ponen por el id, como las bajas)."""
        existentes = {propiedad.get('key') for propiedad in cliente.propiedades()}
        for clave in [PROPIEDADES[campo] for campo in campos]:
            if clave not in existentes:
                cliente.crear_propiedad(clave)
        contactos = {}
        for contacto in cliente.contactos_del_segmento(segmento):
            correo = correo_valido(contacto.get('email'))
            if correo and not contacto.get('unsubscribed') and contacto.get('id'):
                contactos.setdefault(correo, contacto['id'])
        return contactos

    @api.model
    def _revisar_dato_subido(self, cliente, contacto, propiedades):
        """Lee de vuelta un contacto recién puesto: si Resend no guardó lo que se le mandó, no sale nada (mejor no
        enviar que enviar un correo con un dato en blanco)."""
        guardado = cliente.contacto(contacto).get('properties') or {}
        for clave, esperado in propiedades.items():
            valor = guardado.get(clave)
            if (valor.get('value') if isinstance(valor, dict) else valor) != esperado:
                raise RC.ErrorResend(self.env._(
                    'Resend no guardó los datos de cada persona como se le mandaron: no salió nada. Avísale a quien '
                    'administra el sistema.'))
