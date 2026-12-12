"""SEO técnico del sitio público (docs/SEO.md): lo que Google lee y la persona no ve en pantalla.

* **Títulos y descripciones al compartir.** Las páginas que no son un «registro del sitio» (Visítanos, la política de
  privacidad, el catálogo, la campaña, «Socios») dicen su título y su descripción con ``<t t-set="additional_title">`` y
  ``<t t-set="meta_description">``, pero Odoo (1) vuelve a calcular ``meta_description`` y se la pisa y (2) arma
  ``og:title``/``twitter:title`` con el NOMBRE DE LA VISTA («D'CASA: página Visítanos», «Products») y no pone
  ``og:description``. Resultado en Google y al pegar el enlace en WhatsApp: sin descripción y con un título interno.
  ``website._dcasa_meta_social`` (views/seo_templates.xml) deja el título y la descripción que la página ya dice.
* **Descripción de cada categoría.** Las categorías de la tienda decían la descripción de toda la tienda (duplicada
  para Google); ahora cada una dice la suya con su nombre real y lo que el sitio ya promete (precios claros, zonas de
  entrega). Lo que se escriba en el editor manda.
* **Sitemap con fecha.** ``lastmod`` de cada ficha = su última modificación (Odoo solo la pone en las páginas del
  editor). Google la usa para volver primero a lo que cambió; por eso solo va donde es cierta.
* **Texto alternativo de las fotos de producto.** La ficha dice «CAMA KING BEIGE 6877» en la foto principal y «Cama king
  (2)», «Cama king (3)»… (el nombre del archivo) en las demás: ni para el lector de pantalla ni para Google Imágenes.
  Pasa a ser el nombre del mueble en formato título y, en las demás fotos, «… - foto 2», «… - foto 3».
* **Páginas del sitio que traían texto de ejemplo de Odoo** («Contact Us», «Esta es la página "Contáctenos" del sitio
  web»): ``website._dcasa_seo_paginas`` las deja con título y descripción reales, sin pisar lo que se escriba a mano.
"""
import re

from markupsafe import Markup

from odoo import api, fields, models
from odoo.addons.dcasa_base.nombres import nombre_para_cliente
from odoo.exceptions import ValidationError
from odoo.tools.json import scriptsafe as json_scriptsafe

from .nombres_cliente import pagina_del_cliente

# La dirección de una ficha en el sitemap: /shop/<nombre>-<id> (las categorías son /shop/category/<nombre>-<id>).
RE_FICHA_EN_SITEMAP = re.compile(r'^/shop/(?!category/)[^/]+-(\d+)$')

# Páginas del editor con SEO propio de D'CASA, como ``SEO_PORTADA`` (models/website.py) para la portada. Solo cosas que
# el sitio ya dice o que son datos reales de la empresa (CLAUDE.md): nada de cifras ni promesas.
SEO_PAGINAS = {
    '/contactus': {
        'website_meta_title': "Contáctanos | D'CASA Panamá",
        'website_meta_description': (
            'Escríbenos por WhatsApp y te respondemos con precio, medidas y disponibilidad, o déjanos tu mensaje. '
            "D'CASA Panamá, frente al Parque Libertadores, La Chorrera."),
    },
}
# Valores que se pueden pisar: vacíos y los de ejemplo de Odoo (en inglés y en español). Lo que se escriba desde el
# editor (Sitio web > SEO) no se toca.
SEO_PAGINAS_REEMPLAZABLES = {
    '/contactus': {
        'website_meta_title': {'', 'Contact Us', 'Contáctenos', "Contact Us | D'CASA Panamá"},
        'website_meta_description': {
            '',
            'This is the contact us page of the website',
            'Esta es la página "Contáctenos" del sitio web',
            'Esta es la página «Contáctenos» del sitio web',
        },
    },
}


def texto_plano(valor):
    """El texto que dice una variable de QWeb, sin las entidades de HTML: el título de la pestaña llega como ``Markup``
    con «D&#39;CASA» ya escapado y, como atributo de un ``<meta>``, se escaparía por segunda vez («&amp;#39;»)."""
    return valor.unescape() if isinstance(valor, Markup) else str(valor or '')


class Website(models.Model):
    _inherit = 'website'

    dcasa_seo_disponibilidad = fields.Boolean(
        'Decirle a Google si hay existencias', default=False,
        help='Encendido: la ficha de cada mueble le dice a Google lo mismo que le dice al cliente (disponible, quedan '
             'pocas o agotado), nunca el número. Apagado (de fábrica): Google no recibe nada de existencias.')

    def _dcasa_descripcion_categoria(self, categoria):
        """La descripción para Google de una categoría de la tienda («Recámaras en D'CASA Panamá, La Chorrera…»), con su
        nombre real y lo que el sitio ya dice de sí (precios claros y zonas de entrega, como en la portada). Si la
        persona la escribió en el editor (SEO de la categoría), manda la suya."""
        self.ensure_one()
        propia = (categoria.sudo().website_meta_description or '').strip()
        if propia:
            return propia
        return (f"{categoria.sudo().name} en D'CASA Panamá, La Chorrera. Precios claros y entregas en Panamá Oeste, "
                f"Panamá y Colón. Escríbenos por WhatsApp.")

    def _dcasa_json_ld_sitio(self):
        """Datos estructurados ``WebSite`` de la portada (el nombre del sitio en los resultados de Google); ``''`` si
        solo hay una URL local (nunca se le manda a Google la dirección de una máquina)."""
        self.ensure_one()
        base = self._dcasa_url_publica()
        if not base:
            return ''
        return json_scriptsafe.dumps(
            {'@context': 'https://schema.org', '@type': 'WebSite', 'name': self.company_id.name, 'url': base},
            ensure_ascii=False)

    def _dcasa_meta_social(self, meta, seo_object, titulo, descripcion):
        """Las etiquetas ``og:``/``twitter:`` de una página con el título y la descripción que la página ya dice.

        ``meta`` es el diccionario de Odoo (``opengraph_meta`` o ``twitter_meta``). Solo se toca lo que Odoo armó con el
        nombre interno de la vista (``«<nombre de la vista> | <sitio>»``): un título puesto a propósito (el SEO de la
        portada, el nombre de un producto) se respeta, y la descripción solo se agrega si falta.
        """
        self.ensure_one()
        meta = dict(meta or {})
        prefijo = next((p for p in ('og', 'twitter') if f'{p}:title' in meta), None)
        if not prefijo:
            return meta
        nombre_vista = ''
        if seo_object and getattr(seo_object, '_fields', None) and 'name' in seo_object._fields:
            nombre_vista = seo_object.sudo().name or ''
        generico = f'{nombre_vista} | {self.name}' if nombre_vista else self.name
        titulo = texto_plano(titulo).strip()
        if titulo and meta[f'{prefijo}:title'] == generico and titulo != generico:
            meta[f'{prefijo}:title'] = titulo
        descripcion = ' '.join(texto_plano(descripcion).split())
        if descripcion and not meta.get(f'{prefijo}:description'):
            meta[f'{prefijo}:description'] = descripcion
        return meta

    def _enumerate_pages(self, query_string=None, force=False):
        """El sitemap: lo de Odoo y, en cada ficha, ``lastmod`` = su última modificación (``write_date``)."""
        paginas = list(super()._enumerate_pages(query_string=query_string, force=force))
        ids = {}
        for pagina in paginas:
            if not pagina.get('lastmod') and (ficha := RE_FICHA_EN_SITEMAP.match(pagina.get('loc') or '')):
                ids.setdefault(int(ficha.group(1)), []).append(pagina)
        if ids:
            # sudo: es la fecha de modificación de lo que ya está publicado; el visitante del sitemap no lee productos.
            filas = self.env['product.template'].sudo().browse(list(ids)).exists().read(['write_date'])
            for fila in filas:
                if fila['write_date']:
                    for pagina in ids[fila['id']]:
                        pagina['lastmod'] = fila['write_date'].date()
        return iter(paginas)

    @api.model
    def _dcasa_seo_paginas(self):
        """Título y descripción reales en las páginas del editor que traían el texto de ejemplo de Odoo (todas las
        copias por sitio y todos los idiomas). Se corre en cada actualización; solo pisa vacíos y valores de ejemplo."""
        idiomas = list(dict.fromkeys(['en_US', *(c for c, _n in self.env['res.lang'].get_installed())]))
        Pagina = self.env['website.page'].sudo().with_context(active_test=False)
        for url, valores in SEO_PAGINAS.items():
            for pagina in Pagina.search([('url', '=', url)]):
                for idioma in idiomas:
                    en_idioma = pagina.with_context(lang=idioma)
                    cambios = {
                        campo: valor for campo, valor in valores.items()
                        if (en_idioma[campo] or '').strip() in SEO_PAGINAS_REEMPLAZABLES[url][campo]
                        and en_idioma[campo] != valor
                    }
                    if cambios:
                        en_idioma.write(cambios)


# ---------------------------------------------------------------------------------------------------------------------
# Search Console (verificar que dcasapty.com es del negocio)
# ---------------------------------------------------------------------------------------------------------------------
# El campo nativo de Odoo, ``website.google_search_console``, guarda el NOMBRE DEL ARCHIVO de verificación que da
# Search Console («google1234567890abcdef.html») y Odoo ya lo sirve en esa dirección (``/google<16 letras o
# números>.html``, ruta del módulo ``website``). La pantalla de Odoo donde se pega (Ajustes › Sitio web) es del grupo
# «Editor y diseñador», que en D'CASA nadie tiene: por eso se pega en Ajustes › Google Analytics
# (models/seo_ajustes.py), con las mismas reglas que el ID de Google Analytics.
RE_ARCHIVO_SEARCH_CONSOLE = re.compile(r'^google[a-z0-9]{16}\.html$')
RE_CLAVE_SEARCH_CONSOLE = re.compile(r'google([a-z0-9]{16})(?:\.html)?', re.IGNORECASE)


def normalizar_search_console(valor):
    """El nombre del archivo de verificación, venga como venga lo que se copió: el nombre completo, solo los 16
    caracteres o la línea que trae el archivo («google-site-verification: google….html»). Lo que no tiene esa forma se
    devuelve tal cual (sin espacios) para que la validación lo rechace con su mensaje."""
    valor = (valor or '').strip()
    clave = RE_CLAVE_SEARCH_CONSOLE.search(valor)
    if clave:
        return f'google{clave.group(1).lower()}.html'
    if re.fullmatch(r'[A-Za-z0-9]{16}', valor):
        return f'google{valor.lower()}.html'
    return valor


class WebsiteSearchConsole(models.Model):
    _inherit = 'website'

    @api.constrains('google_search_console')
    def _dcasa_revisar_search_console(self):
        for sitio in self:
            archivo = sitio.google_search_console
            if archivo and not RE_ARCHIVO_SEARCH_CONSOLE.match(archivo):
                raise ValidationError(self.env._(
                    'El archivo de verificación de Search Console se llama como «google1234567890abcdef.html» (la '
                    'palabra google y 16 letras o números). Lo que escribiste no tiene esa forma: cópialo otra vez '
                    'del nombre del archivo que te da Search Console al verificar con «Archivo HTML».'))

    def _dcasa_search_console_guardar(self, valor):
        """Guarda el archivo de verificación (normalizado). Lo llama la pantalla de Ajustes; es privado a propósito
        (un ``write`` nuevo en ``website`` sería un método público más por RPC: ``dcasa_base:TestSuperficieRpc``)."""
        valor = normalizar_search_console(valor)
        for sitio in self:
            if (sitio.google_search_console or '') != valor:
                sitio.google_search_console = valor or False


# ---------------------------------------------------------------------------------------------------------------------
# Texto alternativo de las fotos de producto
# ---------------------------------------------------------------------------------------------------------------------
FOTOS_DE_PRODUCTO = ('product.product', 'product.template', 'product.image')


def alt_de_foto(imagen):
    """El ``alt`` de la foto de un producto en la ficha: el nombre del mueble en formato título y, en las fotos
    adicionales, su número («Cama King Beige 6877 - foto 2»)."""
    if imagen._name == 'product.image':
        producto = imagen.product_tmpl_id or imagen.product_variant_id.product_tmpl_id
        fotos = producto.product_template_image_ids.ids if imagen.product_tmpl_id else \
            imagen.product_variant_id.product_variant_image_ids.ids
        numero = fotos.index(imagen.id) + 2 if imagen.id in fotos else 2   # la 1.ª es la principal
        return f'{nombre_para_cliente(producto.name or "")} - foto {numero}'.strip(' -')
    return nombre_para_cliente(imagen.name or '')


class IrQwebFieldImage(models.AbstractModel):
    _inherit = 'ir.qweb.field.image'

    @api.model
    def record_to_html(self, record, field_name, options):
        """Las fotos de producto de la ficha (``alt-field: name`` en la plantilla de Odoo) dicen el nombre del mueble
        en formato título, no el nombre del archivo ni el nombre interno en MAYÚSCULAS. Con el editor abierto no se
        toca."""
        if (options.get('alt-field') == 'name' and record._name in FOTOS_DE_PRODUCTO
                and not options.get('inherit_branding') and pagina_del_cliente()):
            options = {k: v for k, v in options.items() if k != 'alt-field'} | {'alt': alt_de_foto(record)}
        return super().record_to_html(record, field_name, options)
