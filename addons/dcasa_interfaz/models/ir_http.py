from odoo import api, models
from odoo.http import request

from .tema import hora_en_letras, segundos_para_el_cambio, toca_oscuro

# Las dos galletas del tema (path=/, un año):
#   color_scheme        lo que el panel de Odoo mira en el navegador para dibujar sus gráficas, su editor de código y
#                       sus colores (``cookie.get("color_scheme")``): tiene que decir lo mismo que la hoja de estilos.
#   dcasa_tema_espejo   la copia que deja el SERVIDOR de lo que escribió en la primera. Si las dos dicen lo mismo, la
#                       primera es del servidor y no una orden; si no, la puso alguien a mano en ese navegador.
GALLETA = 'color_scheme'
GALLETA_ESPEJO = 'dcasa_tema_espejo'
UN_ANO = 365 * 24 * 60 * 60


class IrHttp(models.AbstractModel):
    _inherit = 'ir.http'

    @api.private
    def color_scheme(self):
        """Claro u oscuro para el panel del equipo (``/odoo``). Lo decide el servidor al armar la pantalla: así llega ya
        con su tema, sin parpadeo ni recarga.

        Odoo Community trae el andamio (la hoja ``web.assets_web_dark``) pero contesta siempre «light». Aquí manda, en
        este orden: la elección de la persona si no es «Automático» (``res.users.settings.dcasa_tema``: Claro u Oscuro);
        en «Automático» con el cambio por horario encendido, la hora de Panamá contra las horas de la tienda
        (``dcasa.tema.ajuste``); con el cambio apagado, la galleta ``color_scheme=dark`` puesta a mano en ese navegador
        (el interruptor de antes, una prueba). Sin nada de eso, claro, como siempre.

        Privado para RPC: solo lo usa el servidor al armar la página (``webclient_rendering_context``).
        """
        tema = self._dcasa_tema()
        return tema['esquema'] if tema else super().color_scheme()

    @api.private
    def webclient_rendering_context(self):
        """Además de lo de Odoo, deja en el navegador las dos galletas del tema (el panel de Odoo lee ``color_scheme``
        desde JavaScript para sus gráficas, y a esa hora el JavaScript todavía no corrió)."""
        contexto = super().webclient_rendering_context()
        self._dcasa_tema_en_galletas()
        return contexto

    @api.private
    def session_info(self):
        """Suma lo que el panel necesita para mostrar el tema y avisar el cambio de hora (solo al equipo)."""
        info = super().session_info()
        tema = self._dcasa_tema()
        if tema:
            info['dcasa_tema'] = {
                'esquema': tema['esquema'],
                'pref': tema['pref'],
                'manual': tema['manual'],
                'cambia_en_s': tema['cambia_en_s'],
                'cambia_a': tema['cambia_a'],
            }
        return info

    def _dcasa_tema(self):
        """El tema de ESTA petición, decidido una sola vez: ``{'esquema': 'dark'|'light', 'pref', 'manual',
        'cambia_en_s', 'cambia_a'}``. ``None`` fuera del panel del equipo (sin petición web, o quien no es del equipo):
        ahí el esquema de Odoo (claro) no se toca."""
        if not request:
            return None
        decidido = getattr(request, '_dcasa_tema', None)
        if decidido is not None:
            return decidido or None
        decidido = False
        usuario = self.env.user
        if usuario and not usuario._is_public() and usuario._is_internal():
            decidido = self._dcasa_tema_decidir(usuario, request.httprequest.cookies)
        request._dcasa_tema = decidido
        return decidido or None

    def _dcasa_tema_decidir(self, usuario, galletas):
        ajuste = self.env['dcasa.tema.ajuste']
        activo, desde, hasta = ajuste._dcasa_vigente()
        pref = self.env['res.users.settings']._find_or_create_for_user(usuario).dcasa_tema or 'auto'
        tema = {'pref': pref, 'manual': False, 'cambia_en_s': 0, 'cambia_a': ''}
        if pref == 'oscuro':
            tema['esquema'] = 'dark'
        elif pref == 'claro':
            tema['esquema'] = 'light'
        elif activo:
            ahora = ajuste._dcasa_ahora()
            tema['esquema'] = 'dark' if toca_oscuro(ahora, desde, hasta) else 'light'
            tema['cambia_en_s'] = segundos_para_el_cambio(ahora, desde, hasta)
            tema['cambia_a'] = hora_en_letras(hasta if tema['esquema'] == 'dark' else desde)
        elif galletas.get(GALLETA) == 'dark' and galletas.get(GALLETA_ESPEJO) != 'dark':
            # Con el cambio por horario APAGADO sigue valiendo, como antes, el «Modo oscuro» encendido a mano en este
            # navegador (el interruptor de antes, que solo guardaba esa galleta; también como piden la noche las pruebas
            # de otros módulos). Con el cambio ENCENDIDO esa galleta vieja ya no manda: el tema lo deciden la elección
            # de la persona y la hora, y el servidor la reescribe (nadie se queda en oscuro de día sin saber por qué).
            tema['esquema'] = 'dark'
            tema['manual'] = True
        else:
            tema['esquema'] = 'light'
        return tema

    def _dcasa_tema_en_galletas(self):
        """Pone en el navegador lo que el servidor decidió (solo si cambió algo). Un tema puesto a mano en ese navegador
        no se pisa: se respeta tal cual."""
        tema = self._dcasa_tema()
        if not tema or tema['manual']:
            return
        galletas = request.httprequest.cookies
        for nombre in (GALLETA, GALLETA_ESPEJO):
            if galletas.get(nombre) != tema['esquema']:
                request.future_response.set_cookie(nombre, tema['esquema'], max_age=UN_ANO, samesite='Lax')
