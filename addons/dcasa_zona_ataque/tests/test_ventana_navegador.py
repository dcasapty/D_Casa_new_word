"""La ventana de 24 horas del WhatsApp oficial en la pantalla de la Zona (Chromium de verdad; tanda 6, 2026-12-12): la
ficha del caso trae la insignia («Ventana abierta · cierra a las 3:40 p. m. (en 2 h 10 min)» o «Ventana cerrada desde
hace 5 h») y cada tarjeta de la cola, desde el boceto de Hillary (2026-12-19), la dice en corto («Ventana abierta · cierra
en 22 h», «Ventana cerrada · mandar plantilla») con la frase entera en el globo de ayuda; sin nada si el cliente no tiene
chat por el WhatsApp oficial, con la plantilla solo si el ajuste está encendido. Se lee de día y de noche (contraste AA), cabe en 390 px y nunca usa el amarillo."""
from odoo.tests import tagged

from .test_pantalla_comun import PantallaCase

LA_INSIGNIA = """
    const insignia = (donde) => {
        const v = donde && donde.querySelector('.o_za_ventana');
        return v ? {
            estado: v.dataset.ventana, etiqueta: texto(v.querySelector('.o_za_ventana_etiqueta')),
            nota: texto(v.querySelector('.o_za_ventana_nota')), titulo: v.getAttribute('title') || '',
        } : null;
    };
    // En la tarjeta, en corto (boceto de Hillary): la frase entera va en el globo de ayuda («title»).
    const ABIERTA_CORTA = /^Ventana (abierta · cierra en (\\d+ h|\\d+ min)|cierra en (\\d+ h( \\d+ min)?|\\d+ min))$/;
    const CERRADA_CORTA = /^Ventana cerrada( · mandar plantilla)?$/;
    const ABIERTA = /^Ventana abierta · cierra (mañana )?a las \\d{1,2}:\\d{2} [ap]\\. m\\. \\(en (\\d+ h( \\d+ min)?|\\d+ min)\\)$/;
    const CERRADA = /^Ventana cerrada desde hace (\\d+ (h|min)|\\d+ días|menos de 1 min)$/;
    const sinAmarillo = (selector) => {
        for (const el of document.querySelectorAll(selector)) {
            const fondo = getComputedStyle(el).backgroundColor;
            if (fondo === 'rgb(254, 208, 15)') { throw new Error('La insignia no usa el amarillo de la marca: ' + selector); }
        }
    };
    const esperarTarjetas = async (n) => { await esperar(() => tarjetas().length === n, 'las ' + n + ' tarjetas'); };
    const revisarLaCola = () => {
        const a = insignia(de('Ventana Abierta')), c = insignia(de('Ventana Cerrada')), s = insignia(de('Sin Chat Oficial'));
        if (!a || a.estado !== 'abierta' || !ABIERTA_CORTA.test(a.etiqueta)) { throw new Error('La tarjeta abierta dice: ' + JSON.stringify(a)); }
        if (!a.titulo.startsWith('Ventana abierta · cierra ')) { throw new Error('El globo de la abierta: ' + a.titulo); }
        if (!a.titulo.endsWith('Contesta Juan; la Zona espera.')) { throw new Error('La nota de la abierta dice: ' + a.titulo); }
        if (!c || c.estado !== 'cerrada' || !CERRADA_CORTA.test(c.etiqueta)) { throw new Error('La tarjeta cerrada dice: ' + JSON.stringify(c)); }
        if (!/^Ventana cerrada desde hace\\s/.test(c.titulo)) { throw new Error('El globo de la cerrada: ' + c.titulo); }
        if (s) { throw new Error('Sin chat oficial no debía haber insignia: ' + JSON.stringify(s)); }
        return { a, c };
    };
    const revisarLaFicha = async (nombre, esperado) => {
        await abrir(nombre);
        const ficha = document.querySelector('.o_za_detalle .o_za_ventana_ficha');
        if (esperado === null) {
            if (ficha) { throw new Error('La ficha de ' + nombre + ' no debía traer insignia'); }
            return null;
        }
        if (!ficha) { throw new Error('Falta la insignia en la ficha de ' + nombre); }
        const dentro = insignia(ficha.parentElement);
        if (dentro.estado !== esperado) { throw new Error('La ficha de ' + nombre + ' dice ' + JSON.stringify(dentro)); }
        return dentro;
    };
"""


class VentanaNavegadorCase(PantallaCase):

    def setUp(self):
        super().setUp()
        self.abierta = self.cliente('Ventana Abierta', horas=20, persona=self.persona)
        self.cerrada = self.cliente('Ventana Cerrada', horas=29, persona=self.persona)
        partner = self.env['res.partner'].create({'name': 'Sin Chat Oficial', 'phone': '+507 6999-0001'})
        self.sin_chat = self.Caso._abrir(partner, 'propio', origen='propio', ingreso_por='persona',
                                         persona=self.persona, canal='pantalla', usuario=self.persona)

    def encender_las_plantillas(self):
        self.env['dcasa.juan.ajustes'].obtener().write({'plantillas_oficiales_activas': True,
                                                        'canal_whatsapp_cloud': True})
        self.env.ref('dcasa_conversaciones.plantilla_meta_seguimiento_interes').estado = 'aprobada'


@tagged('post_install', '-at_install')
class TestLaVentanaEnLaComputadora(VentanaNavegadorCase):

    def test_la_cola_y_la_ficha_dicen_la_ventana_y_se_leen_de_dia(self):
        self.navegador(LA_INSIGNIA + """
            await esperarTarjetas(3);
            revisarLaCola();
            // en la ficha, la frase entera
            const enFicha = await revisarLaFicha('Ventana Abierta', 'abierta');
            if (!ABIERTA.test(enFicha.etiqueta)) { throw new Error('La ficha dice otra cosa: ' + enFicha.etiqueta); }
            // los espacios que no se parten: «3:40 p. m.» y «(en 2 h)» no se cortan por la mitad
            if (!document.querySelector('.o_za_detalle .o_za_ventana_ficha').parentElement.querySelector('.o_za_ventana_etiqueta').textContent.includes('\u00a0')) { throw new Error('La insignia no trae espacios que no se parten'); }
            await revisarLaFicha('Ventana Cerrada', 'cerrada');
            await revisarLaFicha('Sin Chat Oficial', null);
            if (leible([['.o_za_ventana_etiqueta', 4.5], ['.o_za_ventana_nota', 4.5]]) < 1) { throw new Error('No se vio ninguna insignia'); }
            sinAmarillo('.o_za_ventana_etiqueta');
            sinScrollDeLado('la computadora');
            sinErrores();
        """)

    def test_de_noche_tambien_se_lee(self):
        self.navegador(LA_INSIGNIA + """
            await esperarTarjetas(3);
            revisarLaCola();
            await revisarLaFicha('Ventana Abierta', 'abierta');
            if (leible([['.o_za_ventana_etiqueta', 4.5], ['.o_za_ventana_nota', 4.5]]) < 2) { throw new Error('No se vieron las insignias'); }
            const fondo = getComputedStyle(document.querySelector('.o_za_ventana_etiqueta')).backgroundColor;
            if (fondo === 'rgb(228, 236, 253)' || fondo === 'rgb(238, 241, 246)') { throw new Error('La insignia no tiene su versión de noche: ' + fondo); }
            sinAmarillo('.o_za_ventana_etiqueta');
            sinErrores();
        """, cookies={'color_scheme': 'dark'})

    def test_la_plantilla_no_se_nombra_con_el_ajuste_apagado(self):
        self.navegador(LA_INSIGNIA + """
            await esperarTarjetas(3);
            if (document.body.textContent.toLowerCase().includes('plantilla')) { throw new Error('Nombra una plantilla con el ajuste apagado'); }
            sinErrores();
        """)

    def test_con_el_ajuste_encendido_la_cerrada_dice_que_se_puede_mandar_una_plantilla(self):
        self.encender_las_plantillas()
        self.navegador(LA_INSIGNIA + """
            await esperarTarjetas(3);
            const c = insignia(de('Ventana Cerrada'));
            if (!c || c.etiqueta !== 'Ventana cerrada · mandar plantilla' || !c.titulo.endsWith('Se puede mandar una plantilla oficial.')) { throw new Error('La cerrada dice: ' + JSON.stringify(c)); }
            const a = insignia(de('Ventana Abierta'));
            if ((a.etiqueta + a.titulo).toLowerCase().includes('plantilla')) { throw new Error('La abierta no debía hablar de plantillas'); }
            const ficha = await revisarLaFicha('Ventana Cerrada', 'cerrada');
            if (ficha.nota !== 'Se puede mandar una plantilla oficial.') { throw new Error('La ficha dice: ' + JSON.stringify(ficha)); }
            // la insignia solo informa; el botón «Plantilla» de la caja (2026-12-14) es el único que manda una
            const botones = [...document.querySelectorAll('.o_za button:not(.o_za_tarjeta)')].filter((b) => texto(b).toLowerCase().includes('plantilla'));
            if (botones.length !== 1 || !botones[0].classList.contains('o_za_plantilla_boton')) { throw new Error('Solo va el botón «Plantilla» de la caja: ' + botones.map(texto).join(' | ')); }
            sinErrores();
        """)


@tagged('post_install', '-at_install')
class TestLaVentanaEnElCelular(VentanaNavegadorCase):

    def setUp(self):
        super().setUp()
        self.browser_size = '390x844'
        self.touch_enabled = True

    def test_cabe_en_390_px_y_la_ficha_la_trae(self):
        self.encender_las_plantillas()   # el caso más largo: etiqueta, nota de la plantilla y la línea del QR
        self.navegador(LA_INSIGNIA + """
            await esperarTarjetas(3);
            sinScrollDeLado('la lista');
            const caben = (donde) => {
                for (const el of document.querySelectorAll('.o_za_ventana')) {
                    const caja = el.closest('.o_za_tarjeta, .o_za_detalle');
                    if (!caja) { continue; }
                    const r = el.getBoundingClientRect(), r2 = caja.getBoundingClientRect();
                    if (r.right > r2.right + 1 || r.left < r2.left - 1 || r.right > window.innerWidth + 1) {
                        throw new Error(donde + ': la insignia se sale: ' + JSON.stringify([r.left, r.right, r2.right, window.innerWidth]));
                    }
                }
            };
            caben('la tarjeta');
            await revisarLaFicha('Ventana Abierta', 'abierta');
            sinScrollDeLado('la ficha');
            caben('la ficha');
            if (leible([['.o_za_ventana_etiqueta', 4.5], ['.o_za_ventana_nota', 4.5]]) < 1) { throw new Error('No se vio la insignia'); }
            sinErrores();
        """)
