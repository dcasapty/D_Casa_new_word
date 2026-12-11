"""Calentar los paquetes de recursos (JS y CSS) antes de abrir el puerto (velocidad tras iniciar sesión, 2026-12-11).

Odoo no arma un paquete (``web.assets_web``, ``web.assets_frontend``...) hasta que el navegador lo pide por su
dirección (``/web/assets/<huella>/<nombre>``): compila el SCSS y minifica el JS en Python, ~10 s de CPU con los 38
módulos. Tras cada despliegue la huella cambia (las fechas de los archivos son otras), así que **la primera persona en
entrar paga esa compilación**: medido en local con 1 vCPU, 9,0 s hasta el menú contra 1,7 s con todo caliente; con tres
personas a la vez, cada pedido compila por su cuenta (3x la CPU) y el menú tardó 22 s.

Esto arma esos mismos paquetes, con los mismos parámetros que usa el navegador (así sale la misma huella), y los deja
guardados como adjuntos (en R2 en producción). Lo llama ``docker/entrypoint.sh`` una vez por versión, **antes** de
abrir el puerto, con ``odoo shell``. Nunca impide arrancar: un paquete que falla se anota y Odoo lo arma cuando alguien
lo pida, como antes. No toca datos del negocio: solo adjuntos ``/web/assets/...``.
"""
import logging
import time

from odoo import api, models

_logger = logging.getLogger(__name__)

# (paquete, tipo): lo que pide el navegador del equipo al entrar (`web.webclient_bootstrap`), con su `<link>` y
# `<script>`.
PAQUETES_DEL_EQUIPO = (
    ('web.assets_web', 'js'),
    ('web.assets_web', 'css'),
    # `media="print"`: el navegador lo baja igual al cargar la página.
    ('web.assets_web_print', 'css'),
    # El SharedWorker del bus (avisos en vivo).
    ('bus.websocket_worker_assets', 'js'),
)
# Quien enciende el modo oscuro (cookie `color_scheme=dark`) pide este CSS en lugar de `web.assets_web` (el JS es el
# mismo).
PAQUETES_MODO_OSCURO = (('web.assets_web_dark', 'css'),)
# La página pública y el login (con la huella de cada sitio: `/web/assets/<sitio>/<huella>/...`).
PAQUETES_DEL_SITIO = (
    ('web.assets_frontend_minimal', 'js'),
    ('web.assets_frontend', 'css'),
    ('web.assets_frontend_lazy', 'js'),
)


class DcasaCalentar(models.AbstractModel):
    _name = 'dcasa.calentar'
    _description = 'Calentar los paquetes de recursos tras un despliegue'

    @api.model
    def _paquetes(self, modo_oscuro=True):
        """``(nombre, tipo, parámetros)`` de cada paquete que el navegador pide y que existe en esta base."""
        # Los mismos parámetros que arma Odoo al pintar la página: sin sitio web en el equipo, con el sitio en lo
        # público.
        del_equipo = dict(self.env['ir.asset']._get_asset_params())
        paquetes = [(nombre, tipo, del_equipo) for nombre, tipo in PAQUETES_DEL_EQUIPO]
        if modo_oscuro:
            paquetes += [(nombre, tipo, del_equipo) for nombre, tipo in PAQUETES_MODO_OSCURO]
        if 'website' in self.env:
            for sitio in self.env['website'].search([]):
                paquetes += [(nombre, tipo, dict(del_equipo, website_id=sitio.id))
                             for nombre, tipo in PAQUETES_DEL_SITIO]
        return paquetes

    @api.model
    def _calentar(self, confirmar=False, modo_oscuro=True):
        """Arma cada paquete (si ya existe con esa huella no hace nada) y devuelve un informe por paquete.

        Un paquete que falla (p. ej. R2 caído) se deshace solo y no impide los demás. Con ``confirmar`` se hace commit
        después de cada uno: si el arranque corta esto por tiempo, lo ya armado queda.
        """
        informe = []
        for nombre, tipo, parametros in self._paquetes(modo_oscuro=modo_oscuro):
            inicio = time.monotonic()
            fila = {'paquete': nombre, 'tipo': tipo, 'sitio': parametros.get('website_id') or 0,
                    'ok': True, 'error': ''}
            try:
                with self.env.cr.savepoint():
                    paquete = self.env['ir.qweb']._get_asset_bundle(
                        nombre, css=tipo == 'css', js=tipo == 'js', debug_assets=False, rtl=False,
                        assets_params=parametros, autoprefix=False)
                    archivos = paquete.stylesheets if tipo == 'css' else paquete.javascripts
                    fila['vacio'] = not archivos
                    if archivos:
                        adjunto = paquete.css() if tipo == 'css' else paquete.js()
                        fila['url'] = adjunto.url if adjunto else ''
                if confirmar:
                    self.env.cr.commit()
            except Exception as error:  # noqa: BLE001 - nunca impide el arranque; se anota y se sigue
                fila.update(ok=False, error=f'{type(error).__name__}: {error}'[:300])
                self.env.invalidate_all()
                _logger.warning('Calentar %s (%s): %s', nombre, tipo, fila['error'])
            fila['segundos'] = round(time.monotonic() - inicio, 2)
            informe.append(fila)
        return informe
