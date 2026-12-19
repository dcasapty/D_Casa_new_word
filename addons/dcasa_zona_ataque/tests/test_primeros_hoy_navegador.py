"""«Primeros mensajes hoy» y el aviso de WhatsApp bloqueado, en la pantalla de la Zona (Chromium de verdad).

* El contador dice «Primeros mensajes hoy: N» (o «N de M» con tope), en la pestaña «Resultados» (rediseño de Hillary,
  2026-12-19: arriba quedan solo las tres cifras de lo que urge), y sube cuando la persona manda un primer mensaje.
* Si WhatsApp bloqueó el número y la Zona se pausó sola, el aviso de arriba dice por qué; Gerencia reanuda con el botón de
  siempre y la pantalla le dice claro que WhatsApp sigue bloqueado.
"""
from odoo.addons.dcasa_conversaciones.tests.common import respuesta_http
from odoo.tests import tagged

from .test_bloqueo_whatsapp import SALUD_BLOQUEADA
from .test_pantalla_comun import GERENTE, PantallaCase


@tagged('post_install', '-at_install')
class TestElContadorDePrimerosEnElNavegador(PantallaCase):

    def test_el_contador_dice_n_con_tope_dice_n_de_m_y_sube_al_mandar_un_primer_mensaje(self):
        for nombre in ('Uno Contador', 'Dos Contador'):
            self.la_zona_escribe(self.cliente(nombre, persona=self.persona))
        self.cliente('Tres Contador', persona=self.persona)
        # Sin tope: «Primeros mensajes hoy: 2»; el contador está en «Resultados» (ya no arriba) y dice qué cuenta
        self.navegador("""
            await esperar(() => tarjetas().length === 3, 'las tarjetas');
            if (document.querySelector('.o_za_encabezado .o_za_cifra_primeros')) { throw new Error('El contador ya no va arriba'); }
            document.querySelector('.o_za_pestana[data-funcion=resultados]').click();
            const contador = await esperar(() => document.querySelector('.o_za_mis_resultados .o_za_cifra_primeros'), 'el contador en Resultados');
            if (!visible(contador)) { throw new Error('El contador no se ve'); }
            if (texto(contador) !== 'Primeros mensajes hoy: 2') { throw new Error('El contador dice: ' + texto(contador)); }
            if (!texto(document.querySelector('.o_za_cifra_mensajes')).includes('mensajes de hoy') || !texto(document.querySelector('.o_za_cifra_horas')).includes('horas conectada')) { throw new Error('Las cifras no dicen qué son'); }
            if (!(contador.title || '').includes('No cuenta lo que falló')) { throw new Error('Falta decir qué cuenta'); }
            if (contador.getBoundingClientRect().height > 60) { throw new Error('El contador no debía partirse: ' + contador.getBoundingClientRect().height); }
            if (contraste(contador) < 4.5) { throw new Error('Se lee mal'); }
            sinScrollDeLado('el encabezado');
            sinErrores();
        """)
        # Con tope de la Zona: «2 de 40»; y al mandar el primer mensaje del tercero sube a «3 de 40» sin recargar
        self.env['dcasa.za.ajustes'].obtener().primeros_por_dia = 40
        self.navegador("""
            await esperar(() => tarjetas().length === 3, 'las tarjetas');
            document.querySelector('.o_za_pestana[data-funcion=resultados]').click();
            const contador = await esperar(() => document.querySelector('.o_za_cifra_primeros'), 'el contador');
            if (texto(contador) !== 'Primeros mensajes hoy: 2 de 40') { throw new Error('El contador dice: ' + texto(contador)); }
            aqui('.o_za_pestana', 'Clientes').click();
            await esperar(() => tarjetas().length === 3, 'que vuelvan los clientes');
            await abrir('Tres Contador');
            await escribir(document.querySelector('#o_za_texto'), "__TEXTO__");
            document.querySelector('.o_za_enviar').click();
            await esperar(() => aqui('.o_za_chat .o_za_msg_nuestro', "__TEXTO__"), 'el mensaje en el chat');
            document.querySelector('.o_za_pestana[data-funcion=resultados]').click();
            await esperar(() => texto(document.querySelector('.o_za_cifra_primeros')) === 'Primeros mensajes hoy: 3 de 40', 'que suba a 3 de 40');
            sinErrores();
        """.replace('__TEXTO__', "Buenos días, soy Hillary de D'CASA. ¿Pudiste ver la cotización de la cama?"))

    def test_en_el_celular_el_contador_cabe_sin_scroll_de_lado(self):
        self.browser_size = '390x844'
        self.touch_enabled = True
        self.la_zona_escribe(self.cliente('Celular Contador', persona=self.persona))
        self.env['dcasa.za.ajustes'].obtener().primeros_por_dia = 300
        self.navegador("""
            await esperar(() => tarjetas().length === 1, 'la tarjeta');
            document.querySelector('.o_za_nav_item[data-nav=resultados]').click();
            const contador = await esperar(() => visible(document.querySelector('.o_za_cifra_primeros')) && document.querySelector('.o_za_cifra_primeros'), 'el contador a la vista');
            if (texto(contador) !== 'Primeros mensajes hoy: 1 de 300') { throw new Error('El contador dice: ' + texto(contador)); }
            const r = contador.getBoundingClientRect();
            if (r.right > window.innerWidth || r.left < 0) { throw new Error('El contador se sale de la pantalla: ' + r.left + ' ' + r.right); }
            sinScrollDeLado('Resultados en el celular');
        """)


@tagged('post_install', '-at_install')
class TestWhatsappBloqueadoEnElNavegador(PantallaCase):

    bloqueado = False

    def _worker(self, metodo, url, **kw):
        if url.endswith('/odoo/salud') and self.bloqueado:
            self.llamadas.append((metodo, '/odoo/salud', None))
            return respuesta_http(SALUD_BLOQUEADA)
        return super()._worker(metodo, url, **kw)

    def test_pausada_sola_dice_por_que_y_al_reanudar_con_el_puente_bloqueado_se_dice_claro(self):
        caso = self.cliente('Bloqueo Pantalla', persona=self.persona)
        self.la_zona_escribe(caso)
        self.bloqueado = True
        ajustes = self.env['dcasa.za.ajustes'].obtener()
        self.assertEqual(ajustes._vigilar_bloqueo(), 'pausada')
        # La persona ve el motivo (y que no la puede reanudar)
        self.navegador("""
            const aviso = await esperar(() => document.querySelector('.o_za_pausa'), 'el aviso de pausa');
            const t = texto(aviso);
            if (!t.includes('La Zona está en pausa') || !t.includes('WhatsApp bloqueó o limitó el número')) { throw new Error('No dice por qué: ' + t); }
            if (!t.includes('WhatsApp sigue bloqueando el número') || !t.includes('La reanuda Gerencia')) { throw new Error('Aviso: ' + t); }
            if (t.includes('La pausó')) { throw new Error('No la pausó una persona: ' + t); }
            if (aqui('button', 'Reanudar')) { throw new Error('La persona no reanuda'); }
            sinErrores();
        """)
        # Gerencia reanuda con el botón de siempre: se reanuda, pero se le dice claro que WhatsApp sigue bloqueado
        self.navegador("""
            const aviso = await esperar(() => document.querySelector('.o_za_pausa'), 'el aviso de pausa para Gerencia');
            (await esperar(() => aviso.querySelector('.o_za_boton_reanudar'), 'el botón de reanudar')).click();
            const bloqueo = await esperar(() => document.querySelector('.o_za_whatsapp_bloqueado'), 'el aviso de que WhatsApp sigue bloqueado');
            if (!texto(bloqueo).includes('WhatsApp sigue bloqueando el número') || !texto(bloqueo).includes('nada sale hasta que el puente se reconecte')) { throw new Error('Aviso: ' + texto(bloqueo)); }
            await esperar(() => !document.querySelector('.o_za_pausa:not(.o_za_whatsapp_bloqueado)'), 'que se quite la pausa');
            await esperar(() => document.querySelector('.o_za_boton_rojo'), 'que vuelva el botón rojo');
            const toast = await esperar(() => document.querySelector('.o_notification'), 'el aviso emergente');
            if (!texto(toast).includes('WhatsApp sigue bloqueando el número')) { throw new Error('El aviso emergente: ' + texto(toast)); }
            sinErrores();
        """, login=GERENTE)
        self.env.invalidate_all()
        ajustes = self.env['dcasa.za.ajustes'].obtener()
        self.assertFalse(ajustes.pausada)
        self.assertIsNone(ajustes._vigilar_bloqueo(), 'no se vuelve a pausar sola por el mismo bloqueo')
        self.assertFalse(ajustes.pausada)
