# ruff: noqa: E501  (JavaScript del navegador embebido en texto, como en las demás pruebas *_navegador.py)
"""La Zona con la misma piel que Conversaciones, el borde que se arrastra y las ventanas que se mueven (2026-12-18).

La dueña: «Debería ser igual que en conversaciones… ahora mismo está el modo oscuro y hay ciertos botones en blanco con
textos blancos, no hay contraste… Es como si fuese un injerto». Ver docs/AUDITORIA_ZONA_VISUAL.md.

* De día y de noche, el fondo, las superficies, los chips y los botones son los tokens `--dc-*` de Conversaciones (no una
  paleta propia) y lo elegido (la pestaña «Clientes», el filtro activo) es azul de relleno con letra blanca: de noche ya
  no es blanco sobre blanco.
* El borde entre la lista y el cliente se arrastra, también con el teclado; el ancho queda recordado para la persona y el
  doble clic lo deja como estaba. En el celular no hay borde.
* Las ventanas («Nuevo cliente», «Cerrar venta») se mueven tomándolas por su cabecera; doble clic las devuelve.
"""
from odoo.tests import tagged

from .test_pantalla_comun import PantallaCase

# El valor calculado de un token `--dc-*` (el mismo que pinta Conversaciones), pasado a `rgb(...)` por el navegador.
TOKEN = """
const token = (nombre, respaldo) => {
    const p = document.createElement('div');
    p.style.color = 'var(' + nombre + (respaldo ? ', ' + respaldo : '') + ')';
    document.body.appendChild(p);
    const c = getComputedStyle(p).color;
    p.remove();
    return c;
};
const fondo = (sel) => getComputedStyle(document.querySelector(sel)).backgroundColor;
const igual = (a, b, que) => { if (a !== b) { throw new Error(que + ': ' + a + ' en vez de ' + b); } };
"""


@tagged('post_install', '-at_install')
class TestLaZonaSeVeComoConversaciones(PantallaCase):

    def sembrar(self):
        caso = self.cliente('Rosa Tema', cotizar=True, persona=self.persona)
        self.la_zona_escribe(caso)
        self.el_cliente_contesta(caso, 'Hola, ¿todavía la tienen?', minutos=2)
        self.cliente('Sara Tema', persona=self.persona)

    def recorrido(self):
        return TOKEN + """
            await esperar(() => tarjetas().length === 2, 'las tarjetas');
            // Se abre sin filtros: se prende «Míos» para ver el elegido.
            document.querySelector('.o_za_chips .o_za_chip[data-filtro=mios]').click();
            await esperar(() => document.querySelector('.o_za_chips .o_za_chip.o_activa[data-filtro=mios]'), 'Míos prendido');
            await pausa(600);   // que terminen las transiciones de color (180 ms) del filtro elegido
            // El fondo y las superficies son los de Conversaciones (los `--dc-*`), no el hueso.
            igual(fondo('.o_za'), token('--dc-niebla'), 'El fondo de la Zona');
            igual(fondo('.o_za_col_cola'), token('--dc-blanco'), 'La lista');
            igual(fondo('.o_za_col_cola > .o_za_barra'), token('--dc-blanco'), 'La fila de pestañas');
            // Lo elegido: el azul de relleno con letra blanca (de noche el «navy» se volvía casi blanco con letra blanca).
            const relleno = token('--dc-relleno', 'var(--dc-azul-600)');
            igual(fondo('.o_za_pestana.o_activa'), relleno, 'La pestaña elegida');
            igual(getComputedStyle(document.querySelector('.o_za_pestana.o_activa')).color, 'rgb(255, 255, 255)', 'La letra de la pestaña elegida');
            // El segmento elegido (boceto de Hillary): la superficie sobre la franja perla, con el número en azul.
            const chip = document.querySelector('.o_za_chips .o_za_chip.o_activa');
            igual(getComputedStyle(chip).backgroundColor, token('--dc-blanco'), 'El filtro elegido');
            igual(getComputedStyle(chip.querySelector('.o_za_cuenta')).color, token('--dc-azul-600'), 'El número del filtro elegido');
            leible([['.o_za_pestana', 4.5], ['.o_za_atajo span', 4.5], ['.o_za_chip', 4.5], ['.o_za_chip_mas', 4.5],
                    ['.o_za_seccion_titulo span', 4.5],
                    ['.o_za_tarjeta .o_za_cliente', 4.5], ['.o_za_ultimo', 4.5], ['.o_za_atiende', 4.5]]);
            // Sin títulos en Anton ni Oswald: la letra del panel (Inter), como Conversaciones.
            for (const sel of ['.o_za_pestana', '.o_za_seccion_titulo']) {
                const letra = getComputedStyle(document.querySelector(sel)).fontFamily;
                if (/Anton|Oswald/.test(letra)) { throw new Error(sel + ' sigue en ' + letra); }
            }
            await abrir('Rosa Tema');
            // Lo nuestro: la burbuja de la vendedora de Conversaciones (relleno con letra blanca); la caja, su `.o_dcj_input`.
            igual(fondo('.o_za_msg_nuestro:not(.o_contexto)'), relleno, 'La burbuja de lo nuestro');
            igual(fondo('#o_za_texto'), token('--dc-blanco'), 'La caja de escribir');
            const radio = parseFloat(getComputedStyle(document.querySelector('.o_za_caja .o_za_btn')).borderTopLeftRadius);
            if (radio !== 8) { throw new Error('Los botones llevan el radio de los de Odoo (8 px): ' + radio); }
            leible([['.o_za_msg_nuestro .o_za_msg_meta span', 4.5], ['.o_za_msg_nuestro .o_za_msg_texto', 4.5], ['.o_za_caja .o_za_btn', 4.5],
                    ['.o_za_tono', 4.5], ['.o_za_hecho', 4.5], ['.o_za_detalle_titulo h2', 4.5]]);
            sinErrores();
        """

    def test_de_dia_los_tokens_de_conversaciones(self):
        self.sembrar()
        self.navegador(self.recorrido())

    def test_de_noche_los_tokens_de_conversaciones_y_nada_blanco_sobre_blanco(self):
        self.sembrar()
        self.navegador(self.recorrido(), cookies={'color_scheme': 'dark'})


@tagged('post_install', '-at_install')
class TestElBordeYLasVentanas(PantallaCase):

    def test_el_borde_se_arrastra_se_recuerda_y_vuelve_con_doble_clic(self):
        caso = self.cliente('Rita Borde', persona=self.persona)
        self.cliente('Raúl Borde', persona=self.persona)
        self.navegador("""
            await esperar(() => tarjetas().length === 2, 'las tarjetas');
            const sep = await esperar(() => document.querySelector('.o_za_separador'), 'el separador');
            const cola = () => Math.round(document.querySelector('.o_za_col_cola').getBoundingClientRect().width);
            if (sep.getAttribute('role') !== 'separator' || sep.getAttribute('aria-valuenow') !== '360' || sep.tabIndex !== 0) {
                throw new Error('El separador: ' + sep.outerHTML.slice(0, 200));
            }
            const antes = cola();
            // Con el teclado: la flecha derecha ensancha 20 px (de siempre es la columna angosta del boceto, 360 px) y queda recordado para esta persona.
            sep.focus();
            sep.dispatchEvent(new KeyboardEvent('keydown', { key: 'ArrowRight', bubbles: true }));
            await pausa(150);
            if (cola() !== antes + 20) { throw new Error('La flecha no movió el borde: ' + antes + ' → ' + cola()); }
            const clave = Object.keys(localStorage).find((k) => k.includes('za_ancho_cola'));
            if (!clave || localStorage.getItem(clave) !== String(antes + 20)) { throw new Error('No quedó recordado: ' + clave); }
            // Arrastrando: el borde sigue al puntero (con tope mínimo de 320 px).
            const x = sep.getBoundingClientRect().left;
            sep.dispatchEvent(new PointerEvent('pointerdown', { bubbles: true, button: 0, clientX: x, clientY: 300, pointerId: 1 }));
            document.dispatchEvent(new PointerEvent('pointermove', { bubbles: true, clientX: x + 60, clientY: 300, pointerId: 1 }));
            document.dispatchEvent(new PointerEvent('pointerup', { bubbles: true, clientX: x + 60, clientY: 300, pointerId: 1 }));
            await pausa(150);
            if (Math.abs(cola() - (antes + 80)) > 2) { throw new Error('Arrastrar no movió el borde: ' + cola()); }
            document.dispatchEvent(new PointerEvent('pointermove', { bubbles: true, clientX: 0, clientY: 300 }));
            await pausa(100);
            if (Math.abs(cola() - (antes + 80)) > 2) { throw new Error('El borde siguió moviéndose después de soltar'); }
            sep.dispatchEvent(new KeyboardEvent('keydown', { key: 'Home', bubbles: true }));
            await pausa(150);
            if (cola() !== 320) { throw new Error('Inicio: el mínimo es 320 px: ' + cola()); }
            // Doble clic: el ancho de siempre.
            sep.dispatchEvent(new MouseEvent('dblclick', { bubbles: true }));
            await pausa(150);
            if (cola() !== antes || sep.getAttribute('aria-valuenow') !== '360') { throw new Error('El doble clic no lo devolvió: ' + cola()); }
            sinErrores();
        """)
        self.assertTrue(caso)

    def test_en_el_celular_no_hay_borde_que_arrastrar(self):
        self.cliente('Celia Borde', persona=self.persona)
        self.browser_size = '390x844'
        self.touch_enabled = True
        self.navegador("""
            await esperar(() => tarjetas().length === 1, 'la tarjeta');
            if (document.querySelector('.o_za_separador')) { throw new Error('En el celular no hay separador'); }
            sinScrollDeLado('el celular');
            sinErrores();
        """)

    def test_las_ventanas_se_mueven_por_su_cabecera_y_vuelven_con_doble_clic(self):
        self.cliente('Vera Ventana', cotizar=True, persona=self.persona)
        self.navegador("""
            await esperar(() => tarjetas().length === 1, 'la tarjeta');
            const arrastrar = async (asa, dx, dy) => {
                const r = asa.getBoundingClientRect();
                const x = r.left + 20, y = r.top + r.height / 2;
                asa.dispatchEvent(new PointerEvent('pointerdown', { bubbles: true, button: 0, clientX: x, clientY: y }));
                document.dispatchEvent(new PointerEvent('pointermove', { bubbles: true, clientX: x + dx / 2, clientY: y + dy / 2 }));
                document.dispatchEvent(new PointerEvent('pointermove', { bubbles: true, clientX: x + dx, clientY: y + dy }));
                document.dispatchEvent(new PointerEvent('pointerup', { bubbles: true, clientX: x + dx, clientY: y + dy }));
                await pausa(100);
            };
            // «Nuevo cliente» (la ventana del centro).
            (await atajo('nuevo_cliente')).click();
            const ventana = await esperar(() => document.querySelector('.o_za_panel_funcion'), 'la ventana');
            await pausa(250);
            const r0 = ventana.getBoundingClientRect();
            await arrastrar(ventana.querySelector('.o_za_panel_cabeza h2'), -150, -60);
            const r1 = ventana.getBoundingClientRect();
            if (Math.abs(r1.left - (r0.left - 150)) > 2 || Math.abs(r1.top - (r0.top - 60)) > 2) {
                throw new Error('La ventana no se movió: ' + r0.left + ',' + r0.top + ' → ' + r1.left + ',' + r1.top);
            }
            if (Math.round(r1.width) !== Math.round(r0.width)) { throw new Error('La ventana cambió de ancho al moverse'); }
            // Un clic en la × no la arrastra: la cierra.
            ventana.querySelector('.o_za_panel_cerrar').click();
            await esperar(() => !document.querySelector('.o_za_panel_funcion'), 'que se cierre');
            // «Cerrar venta» (pegada al chat): se despega, flota y el doble clic la devuelve a su lugar.
            await abrir('Vera Ventana');
            document.querySelector('.o_za_funcion_caso').click();
            const lado = await esperar(() => document.querySelector('.o_za_lado .o_za_cv_cabeza h3') && document.querySelector('.o_za_lado'), 'Cerrar venta');
            await pausa(250);
            const l0 = lado.getBoundingClientRect();
            await arrastrar(lado.querySelector('.o_za_cv_cabeza h3'), -300, 40);
            if (!lado.classList.contains('o_za_flotante') || getComputedStyle(lado).position !== 'fixed') { throw new Error('Cerrar venta no se despegó'); }
            const l1 = lado.getBoundingClientRect();
            if (Math.abs(l1.left - (l0.left - 300)) > 2) { throw new Error('Cerrar venta no se movió: ' + l0.left + ' → ' + l1.left); }
            lado.querySelector('.o_za_cv_cabeza h3').dispatchEvent(new MouseEvent('dblclick', { bubbles: true }));
            await pausa(100);
            const l2 = lado.getBoundingClientRect();
            if (lado.classList.contains('o_za_flotante') || Math.abs(l2.left - l0.left) > 2) { throw new Error('El doble clic no la devolvió'); }
            sinErrores();
        """)
