"""Google Analytics tras el aviso de cookies (docs/ANALITICA.md).

La dueña pega el ID de medición (empieza por «G-») en Sitio web › Configuración › Google Analytics. Es el campo nativo
de Odoo (``website.google_analytics_key``): aquí no hay otro campo ni otra tabla, solo una pantalla donde ella sí lo ve
(la sección «Sitio web» de Ajustes es del grupo «Editor y diseñador», que en D'CASA nadie tiene).

Lo que hace Odoo solo, y por qué aquí se quita
----------------------------------------------
Con ``google_analytics_key`` puesta, la plantilla ``website.layout`` mete en el ``<head>`` de TODAS las páginas
``<script src="https://www.googletagmanager.com/gtag/js?id=…">`` y un ``gtag('config', …)``. Esa etiqueta se descarga
**antes** de que la persona acepte las cookies (Odoo solo le pone el «modo de consentimiento» en «denegado»). D'CASA
exige otra cosa: nada de Google carga sin aceptar. ``views/analitica_templates.xml`` quita esas dos etiquetas y deja
solo ``data-dcasa-ga="<ID>"`` en ``#wrapwrap``; ``static/src/js/analitica.js`` carga ``gtag.js`` (una sola vez) cuando
la persona acepta. Es el mismo patrón del píxel de Meta (``dcasa_meta_eventos``).

El atributo solo se escribe cuando se cumple TODO (``_dcasa_analitica_html``):
  · el ID es de verdad un ID de medición de GA4 (``G-XXXXXXXXXX``; los de Tag Manager «GTM-…» no se aceptan: un
    contenedor puede cargar cualquier etiqueta de terceros sin que nadie lo vea en el código);
  · el sitio muestra el aviso de cookies (sin él nadie puede aceptar);
  · el servidor es el de producción (``DCASA_ENTORNO=produccion``): las pruebas y el staging no ensucian la propiedad;
  · quien visita no es del personal con sesión;
  · la página no lleva datos de la persona en su dirección ni a la vista (``pagina_sin_analitica``).
"""
import os
import re

from odoo import api, models
from odoo.exceptions import ValidationError
from odoo.http import request

VARIABLE_ENTORNO = 'DCASA_ENTORNO'   # la fija el Worker: «produccion» o «staging» (sin ella: una máquina cualquiera)

# ID de medición de GA4: «G-» y letras mayúsculas o números (en la práctica 10; se admite un poco de holgura).
RE_ID_MEDICION = re.compile(r'^G-[A-Z0-9]{4,20}$')

# Las mismas páginas que dcasa_meta_eventos deja sin píxel (``pagina_sin_pixel``): Google Analytics manda la dirección
# COMPLETA de la página (y la de la anterior) en cada visita. Un enlace del portal lleva ``?access_token=…`` (abre el
# pedido o la factura con nombre, dirección y celular), una búsqueda puede traer un correo o un celular, y las páginas
# de la cuenta, del inicio de sesión y del formulario de dirección tienen esos datos a la vista.
RUTAS_SIN_ANALITICA = re.compile(
    r'^(?:/[a-z]{2}(?:_[a-z]{2})?)?/(?:my|mi-cuenta|socios|web|odoo|payment|brian|contactus|shop/address|previsualiza-tu-cuarto)(?:/|$)',
    re.IGNORECASE)
# Los parámetros de campaña sí sirven para medir (de ahí viene saber qué anuncio trajo a la persona).
PARAMETROS_DE_CAMPANA = re.compile(r'^(?:utm_[a-z_]+|gclid|fbclid|msclkid|gbraid|wbraid)$')
RE_DATO_DE_PERSONA = re.compile(r'@|\d{7,}')   # un correo o un celular (7 dígitos o más, sin separadores)
RE_SEPARADORES = re.compile(r'[\s().+\-/]')


def es_produccion():
    """Solo ``DCASA_ENTORNO=produccion`` lo dice (la misma regla del píxel de Meta, de Tilopay y de Yappy)."""
    return (os.environ.get(VARIABLE_ENTORNO) or '').strip().lower() == 'produccion'


def normalizar_id(valor):
    """El ID como lo escribió la persona, sin espacios (los copiados suelen traer uno al final) y, si empieza por
    «g-», en mayúsculas. Lo demás se deja tal cual para que la validación lo rechace con su mensaje."""
    valor = (valor or '').strip()
    return valor.upper() if valor[:2].lower() == 'g-' else valor


def pagina_sin_analitica(httprequest):
    """¿Esta página lleva datos de la persona en su dirección o en su contenido? (ver arriba)."""
    if RUTAS_SIN_ANALITICA.match(httprequest.path or ''):
        return True
    for nombre, valor in httprequest.args.items(multi=True):
        if PARAMETROS_DE_CAMPANA.match(nombre):
            continue
        if 'token' in nombre.lower() or RE_DATO_DE_PERSONA.search(RE_SEPARADORES.sub('', valor or '')):
            return True
    return False


class Website(models.Model):
    _inherit = 'website'

    @api.constrains('google_analytics_key')
    def _dcasa_revisar_id_analitica(self):
        for sitio in self:
            clave = sitio.google_analytics_key
            if clave and not RE_ID_MEDICION.match(clave):
                raise ValidationError(self.env._(
                    'El ID de medición de Google Analytics empieza por «G-» y sigue con letras y números, por '
                    'ejemplo G-ABC123XYZ4. Lo que escribiste no tiene esa forma: cópialo otra vez desde Google '
                    'Analytics (Administrar › Flujos de datos › tu sitio web › ID de medición). Los códigos que '
                    'empiezan por «GTM-» o «UA-» no sirven aquí.'))

    def _dcasa_analitica_guardar(self, clave):
        """Guarda el ID de medición (lo normaliza), enciende el aviso de cookies si hace falta y marca las páginas
        guardadas en el borde para volver a armarlas. Lo llama la pantalla de Ajustes; es privado a propósito (un
        ``write`` nuevo en ``website`` sería un método público más por RPC: ``dcasa_base:TestSuperficieRpc``)."""
        clave = normalizar_id(clave)
        for sitio in self:
            if (sitio.google_analytics_key or '') == clave:
                continue
            sitio.google_analytics_key = clave or False
            if sitio._dcasa_analitica_clave() and not sitio.cookies_bar:
                # Sin el aviso nadie puede aceptar y la etiqueta nunca cargaría.
                sitio.cookies_bar = True
            if 'dcasa.tienda.pendiente' in self.env:
                # Las páginas guardadas en el borde llevan el ID en ``data-dcasa-ga``.
                self.env['dcasa.tienda.pendiente']._dcasa_marcar([0], 'google analytics')

    # ------------------------------------------------------------------
    # Lo que dibuja el sitio público
    # ------------------------------------------------------------------

    def _dcasa_analitica_clave(self):
        """El ID de medición del sitio si es de verdad uno (``G-…``); si no, ``None``. No mira la visita ni la
        página."""
        self.ensure_one()
        clave = (self.google_analytics_key or '').strip()
        return clave if RE_ID_MEDICION.match(clave) else None

    def _dcasa_analitica_del_sitio(self):
        """El ID si el SITIO cumple las condiciones (ID válido, aviso de cookies, producción y visita que no es del
        personal), sin mirar la página; si no, ``None``."""
        self.ensure_one()
        clave = self._dcasa_analitica_clave()
        if not (clave and self.cookies_bar):
            return None
        if not es_produccion():
            return None  # staging, local y pruebas: sin Google Analytics (no ensucian la propiedad de la dueña)
        if request and request.env.user._is_internal():
            return None  # el personal con sesión no cuenta como visita
        return clave

    def _dcasa_analitica_html(self):
        """El ID para el atributo del layout (``data-dcasa-ga``), o ``None`` si falta una sola condición o si la
        página lleva datos de la persona (``pagina_sin_analitica``)."""
        clave = self._dcasa_analitica_del_sitio()
        if clave and request and pagina_sin_analitica(request.httprequest):
            return None
        return clave

    def _dcasa_analitica_referer_corto(self):
        """``True`` en una página sin Google Analytics por sus datos, con la medición encendida: que la página
        siguiente no reciba su dirección como «de dónde vino» (``<meta name="referrer" content="origin">``)."""
        return bool(request and pagina_sin_analitica(request.httprequest) and self._dcasa_analitica_del_sitio())
