"""La pantalla «Puesta en marcha» en el navegador (Chromium, con el Worker de Juan falso): se pinta, los grupos se pliegan,
cada botón lleva a la acción correcta, «Comprobar de nuevo» vuelve a mirar, quien no es de Gerencia no la ve, el celular a
390 y 360 px, la noche con contraste AA y el aviso discreto de la pantalla de trabajo."""
import os
from unittest.mock import patch

from odoo import api
from odoo.tests import new_test_user, tagged
from odoo.tools import mute_logger

from .test_pantalla_comun import GERENTE, PERSONA, URL, VENDEDORA, PantallaCase
from .test_resultados_navegador import con_pantalla

URL_PUESTA = '/odoo/zona-de-ataque-puesta-en-marcha'
ADMIN = 'za_ui_admin'

AYUDAS = """
const abrirPuesta = async () => {
    await esperar(() => document.querySelector('.o_za_pm_resumen'), 'el resumen de arriba');
    await esperar(() => !document.querySelector('.o_za_pm_esqueleto'), 'que termine de cargar');
};
const abrirTodo = async () => {
    for (const boton of document.querySelectorAll('.o_za_pm_grupo_boton[aria-expanded=false]')) {
        boton.click();
        await pausa(60);
    }
    await esperar(() => document.querySelectorAll('.o_za_pm_item').length > 0, 'las tarjetas');
};
const item = (clave) => document.querySelector('.o_za_pm_item[data-item=' + clave + ']');
const grupo = (clave) => document.querySelector('.o_za_pm_grupo[data-grupo=' + clave + ']');
const cambiarAjuste = async (id, valores) => {
    const r = await fetch('/web/dataset/call_kw/dcasa.za.ajustes/write', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ jsonrpc: '2.0', method: 'call', params: { model: 'dcasa.za.ajustes', method: 'write', args: [[id], valores], kwargs: {} } }),
    }).then((x) => x.json());
    if (r.error) { throw new Error('No se pudo cambiar el ajuste: ' + JSON.stringify(r.error).slice(0, 200)); }
};
const migas = () => texto(document.querySelector('.o_breadcrumb'));
"""


class PuestaCase(PantallaCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.za_ajustes = cls.env['dcasa.za.ajustes'].obtener()
        cls.admin = new_test_user(cls.env, login=ADMIN, name='Ada Administración',
                                  groups='base.group_user,base.group_system')

    def setUp(self):
        super().setUp()
        # Sin tope por hora y sin Telegram: cosas en «falta», siempre las mismas. Sin cuenta bancaria: la cuenta ya no es
        # parte de la lista (D'CASA ya no recibe transferencias), y así se ve que no hace falta.
        self.za_ajustes.rafaga_por_hora = 0
        self.env.company.partner_id.bank_ids.unlink()

    def puesta(self, codigo, **kw):
        kw.setdefault('login', GERENTE)
        kw.setdefault('url', URL_PUESTA)
        kw.setdefault('timeout', 240)
        self.navegador(AYUDAS + codigo, **kw)


@tagged('post_install', '-at_install')
class TestLaPuestaEnMarchaSePinta(PuestaCase):

    def test_resumen_grupos_y_una_tarjeta_por_cosa_con_su_que_es_y_su_que_pasa(self):
        self.puesta("""
            await abrirPuesta();
            const resumen = texto(document.querySelector('.o_za_pm_resumen h2'));
            await abrirTodo();
            const falta = document.querySelectorAll('.o_za_pm_item.o_falta').length;
            if (!falta) { throw new Error('Con todo vacío debía faltar algo'); }
            const dice = falta === 1 ? 'Te falta 1 cosa para que todo funcione.' : 'Te faltan ' + falta + ' cosas para que todo funcione.';
            if (resumen !== dice) { throw new Error('El resumen no dice lo que falta: «' + resumen + '» y faltan ' + falta); }
            const grupos = [...document.querySelectorAll('.o_za_pm_grupo')].map((g) => g.dataset.grupo).join();
            if (grupos !== 'personas,qr,ventas,sofia,resultados') { throw new Error('Los grupos: ' + grupos); }
            const claves = [...document.querySelectorAll('.o_za_pm_item')].map((i) => i.dataset.item).sort().join();
            const esperadas = 'agentes,boton_rojo,comision,descuento,pagos,personas,qr,senales,sofia,telegram,tope_dia,tope_hora,vuelta_juan,worker';
            if (claves !== esperadas) { throw new Error('Las cosas: ' + claves); }
            for (const tarjeta of document.querySelectorAll('.o_za_pm_item')) {
                const nombre = tarjeta.dataset.item;
                if (!texto(tarjeta.querySelector('h3')) || !texto(tarjeta.querySelector('.o_za_pm_que_es')) || !texto(tarjeta.querySelector('.o_za_pm_si_falta'))) {
                    throw new Error('Falta el título, el «qué es» o el «si falta» en ' + nombre);
                }
                if (!texto(tarjeta.querySelector('.o_za_pm_si_falta')).startsWith('Si falta:')) { throw new Error('«Si falta» mal escrito en ' + nombre); }
                const estado = tarjeta.dataset.estado;
                if (!tarjeta.classList.contains('o_' + estado) || !texto(tarjeta.querySelector('.o_za_pm_etiqueta'))) { throw new Error('Sin etiqueta de estado en ' + nombre); }
            }
            // Cada estado con su vestido: el icono y la pastilla de la tarjeta cambian de color con el estado.
            const color = (el) => getComputedStyle(el).backgroundColor;
            const faltante = document.querySelector('.o_za_pm_item.o_falta .o_za_pm_etiqueta');
            const listo = document.querySelector('.o_za_pm_item.o_listo .o_za_pm_etiqueta');
            if (!listo || color(faltante) === color(listo)) { throw new Error('Listo y falta no se distinguen'); }
            // Los conteos de arriba suman las 14 cosas
            const suma = [...document.querySelectorAll('.o_za_pm_conteo')].reduce((t, c) => t + Number(c.textContent.match(/\\d+/)[0]), 0);
            if (suma !== 14) { throw new Error('Los conteos suman ' + suma); }
            if (!texto(document.querySelector('.o_za_pm_comprobado')).includes('Comprobado hace')) { throw new Error('Falta cuándo se comprobó'); }
            sinErrores();
        """)

    def test_los_valores_de_ahora_salen_sin_secretos(self):
        self.za_ajustes.write({'descuento_max_pct': 8.0, 'primeros_por_dia': 0})
        self.env['res.partner.bank'].create({'acc_number': '0099-TRANSFERENCIA-7788', 'partner_id': self.env.company.partner_id.id})
        self.puesta("""
            await abrirPuesta();
            await abrirTodo();
            if (!texto(item('descuento').querySelector('.o_za_pm_valor')).includes('Hasta 8 %')) { throw new Error('El descuento: ' + texto(item('descuento'))); }
            if (texto(item('tope_dia').querySelector('.o_za_pm_valor')) !== 'Sin tope') { throw new Error('El tope por día: ' + texto(item('tope_dia'))); }
            // «Sin tope» pide confirmar el puente de WhatsApp
            const detalle = texto(item('tope_dia').querySelector('.o_za_pm_detalle'));
            if (!detalle.includes('LIMITE_FRIOS_DIA') || !detalle.includes('Confírmalo')) { throw new Error('Falta el «confírmalo»: ' + detalle); }
            if (item('tope_dia').dataset.estado !== 'cuidado') { throw new Error('Sin tope debía ser «con cuidado»'); }
            // D'CASA ya no recibe transferencias: aunque la empresa tenga su cuenta, ni se pide ni se ofrece
            if (item('banco')) { throw new Error('La cuenta bancaria ya no es parte de la puesta en marcha'); }
            const pagos = texto(item('pagos').querySelector('.o_za_pm_valor'));
            if (pagos.includes('Transferencia')) { throw new Error('La transferencia ya no se ofrece: ' + pagos); }
            const todo = texto(document.querySelector('.o_za_pm'));
            if (todo.includes('7788') || todo.includes('TRANSFERENCIA')) { throw new Error('Ningún dato de la cuenta en la pantalla'); }
            sinErrores();
        """)

    def test_los_grupos_se_pliegan_y_se_abren_y_lo_que_pide_algo_arranca_abierto(self):
        self.puesta("""
            await abrirPuesta();
            // Los grupos que piden algo arrancan abiertos; el resto, plegado
            const qr = grupo('qr').querySelector('.o_za_pm_grupo_boton');
            if (qr.getAttribute('aria-expanded') !== 'true' || !grupo('qr').querySelector('.o_za_pm_item')) { throw new Error('El grupo que pide algo debía arrancar abierto'); }
            qr.click();
            await esperar(() => !grupo('qr').querySelector('.o_za_pm_item'), 'que se pliegue');
            if (qr.getAttribute('aria-expanded') !== 'false') { throw new Error('aria-expanded no cambió'); }
            if (!texto(grupo('qr').querySelector('.o_za_pm_grupo_resumen'))) { throw new Error('El grupo plegado dice cuánto falta'); }
            qr.click();
            await esperar(() => grupo('qr').querySelector('.o_za_pm_item'), 'que se abra');
            if (qr.getAttribute('aria-expanded') !== 'true') { throw new Error('aria-expanded no cambió al abrir'); }
            // Lo que ya está bien no se desplega solo: se abre con un toque
            sinErrores();
        """)

    def test_una_cosa_en_falta_no_se_calla_y_gerencia_no_ve_el_boton_de_usuarios(self):
        """El botón de «Dar el rol» abre Usuarios, que Gerencia no puede cambiar: sale apagado y lo dice, no un error."""
        self.puesta("""
            await abrirPuesta();
            await abrirTodo();
            const personas = item('personas');
            const boton = personas.querySelector('.o_za_pm_boton');
            if (!boton || !boton.disabled) { throw new Error('El botón de Usuarios debía estar apagado para Gerencia'); }
            if (!texto(personas.querySelector('.o_za_pm_sin_permiso')).includes('administrador')) { throw new Error('No dice que lo abre un administrador'); }
            sinErrores();
        """)
        self.puesta("""
            await abrirPuesta();
            await abrirTodo();
            const boton = item('personas').querySelector('.o_za_pm_boton');
            if (!boton || boton.disabled) { throw new Error('El administrador sí abre Usuarios'); }
            sinErrores();
        """, login=ADMIN)


@tagged('post_install', '-at_install')
class TestLosBotonesLlevanAlSitioExacto(PuestaCase):

    def test_ajustes_de_la_zona_y_el_campo_del_tope_por_hora(self):
        self.puesta("""
            await abrirPuesta();
            await abrirTodo();
            const boton = item('tope_hora').querySelector('.o_za_pm_boton');
            if (!texto(item('tope_hora').querySelector('.o_za_pm_donde')).includes('Clientes por hora')) { throw new Error('No dice dónde'); }
            boton.click();
            await esperar(() => document.querySelector('.o_form_view [name=rafaga_por_hora]'), 'el campo del tope por hora en los ajustes de la Zona');
            if (!migas().includes('Puesta en marcha de la Zona de Ataque')) { throw new Error('Migas: ' + migas()); }
            sinErrores();
        """)

    def test_agentes_de_ia_y_de_vuelta_a_la_puesta(self):
        self.puesta("""
            await abrirPuesta();
            await abrirTodo();
            item('agentes').querySelector('.o_za_pm_boton').click();
            await esperar(() => document.querySelector('.o_form_view') && migas().includes('Agentes de IA'), 'la pantalla de Agentes de IA');
            // De vuelta (por las migas) a la puesta en marcha
            document.querySelector('.o_breadcrumb .o_back_button, .o_breadcrumb .breadcrumb-item a').click();
            await abrirPuesta();
            await abrirTodo();
            if (!item('pagos')) { throw new Error('Volvió a la puesta en marcha sin las tarjetas'); }
            sinErrores();
        """, login=ADMIN)

    def test_ajustes_de_juan_cuando_el_whatsapp_esta_apagado(self):
        self.ajustes.qr_seguimiento_activo = False
        self.puesta("""
            await abrirPuesta();
            await abrirTodo();
            if (item('qr').dataset.estado !== 'falta') { throw new Error('Apagado debía faltar'); }
            item('qr').querySelector('.o_za_pm_boton').click();
            await esperar(() => document.querySelector('.o_form_view [name=qr_seguimiento_activo]'), 'el interruptor del WhatsApp de seguimiento en Ajustes de Juan');
            sinErrores();
        """)

    def test_comprobar_de_nuevo_vuelve_a_mirar_y_nada_cambia_solo_por_mirar(self):
        antes = self.za_ajustes.write_date
        self.puesta("""
            await abrirPuesta();
            await abrirTodo();
            if (item('tope_hora').dataset.estado !== 'falta') { throw new Error('Sin tope por hora debía faltar'); }
            const resumenAntes = texto(document.querySelector('.o_za_pm_resumen h2'));
            await cambiarAjuste(""" + str(self.za_ajustes.id) + """, { rafaga_por_hora: 9 });
            const boton = document.querySelector('.o_za_pm_comprobar');
            boton.click();
            await esperar(() => item('tope_hora') && item('tope_hora').dataset.estado === 'listo', 'que «Comprobar de nuevo» vea el tope puesto');
            if (!texto(item('tope_hora').querySelector('.o_za_pm_valor')).includes('9 clientes por hora')) { throw new Error('No dice el tope nuevo'); }
            if (texto(document.querySelector('.o_za_pm_resumen h2')) === resumenAntes) { throw new Error('El resumen no cambió: ' + resumenAntes); }
            // Las cosas que la persona abrió siguen abiertas después de comprobar
            if (!grupo('qr').querySelector('.o_za_pm_item')) { throw new Error('Se cerró el grupo al comprobar'); }
            sinErrores();
        """)
        self.za_ajustes.invalidate_recordset()
        self.assertEqual(self.za_ajustes.rafaga_por_hora, 9)
        self.assertNotEqual(self.za_ajustes.write_date, antes, 'solo cambió por lo que hizo la prueba')


@tagged('post_install', '-at_install')
class TestQuienNoEsDeGerenciaNoLaVe(PuestaCase):

    def test_ni_la_persona_ni_la_vendedora_ven_nada(self):
        for login in (PERSONA, VENDEDORA):
            self.puesta("""
                const falla = await esperar(() => document.querySelector('.o_za_pm_falla'), 'el aviso de que no es para ella');
                if (!texto(falla).includes('Gerencia y administración')) { throw new Error('Aviso: ' + texto(falla)); }
                if (document.querySelector('.o_za_pm_item') || document.querySelector('.o_za_pm_resumen') || document.querySelector('.o_za_pm_reintentar')) {
                    throw new Error('No debía verse nada de la puesta en marcha');
                }
            """, login=login)


@tagged('post_install', '-at_install')
class TestLaPuestaEnElCelular(PuestaCase):

    def _celular(self, ancho):
        self.browser_size = f'{ancho}x844'
        self.touch_enabled = True
        self.puesta("""
            await abrirPuesta();
            await abrirTodo();
            sinScrollDeLado('la puesta en marcha');
            const pantalla = document.querySelector('.o_za_pm');
            if (!['auto', 'scroll'].includes(getComputedStyle(pantalla).overflowY)) { throw new Error('La pantalla no baja con scroll'); }
            const chicos = [];
            for (const el of document.querySelectorAll('.o_za_pm button')) {
                if (!visible(el)) { continue; }
                const r = el.getBoundingClientRect();
                if (r.height < 43.5 || r.width < 43.5) { chicos.push((texto(el) || el.className).slice(0, 30) + ' ' + Math.round(r.width) + 'x' + Math.round(r.height)); }
            }
            if (chicos.length) { throw new Error('Tocables de menos de 44 px: ' + chicos.join(' | ')); }
            // Nada se sale del ancho de la pantalla
            for (const el of document.querySelectorAll('.o_za_pm_item, .o_za_pm_resumen, .o_za_pm_grupo_boton, .o_za_pm_boton')) {
                const r = el.getBoundingClientRect();
                if (r.right > window.innerWidth + 1 || r.left < -1) { throw new Error('Se sale de la pantalla: ' + el.className + ' ' + JSON.stringify(r)); }
            }
            // En el celular el botón de cada cosa ocupa todo el ancho de la tarjeta (se toca fácil)
            const boton = [...document.querySelectorAll('.o_za_pm_boton')].find((b) => !b.disabled && visible(b));
            const cuerpo = boton.closest('.o_za_pm_item_cuerpo').getBoundingClientRect();
            if (boton.getBoundingClientRect().width < cuerpo.width - 2) { throw new Error('El botón debía ocupar todo el ancho'); }
            sinErrores();
        """)

    def test_a_390_px(self):
        self._celular(390)

    def test_a_360_px(self):
        self._celular(360)


@tagged('post_install', '-at_install')
class TestLaPuestaDeDiaYDeNoche(PuestaCase):

    LEIBLE = """
        await abrirPuesta();
        await abrirTodo();
        const vistos = leible([
            ['.o_za_pm_titulo h1', 3], ['.o_za_pm_titulo p', 4.5], ['.o_za_pm_resumen h2', 3], ['.o_za_pm_conteo', 4.5],
            ['.o_za_pm_comprobado', 4.5], ['.o_za_pm_grupo_nombre', 4.5], ['.o_za_pm_grupo_resumen', 4.5],
            ['.o_za_pm_item h3', 4.5], ['.o_za_pm_etiqueta', 4.5], ['.o_za_pm_valor', 4.5], ['.o_za_pm_que_es', 4.5],
            ['.o_za_pm_si_falta', 4.5], ['.o_za_pm_detalle', 4.5], ['.o_za_pm_donde', 4.5], ['.o_za_pm_sin_permiso', 4.5],
            ['.o_za_pm_boton:not([disabled])', 4.5], ['.o_za_pm_comprobar', 4.5],
        ]);
        if (vistos < 40) { throw new Error('Se revisaron muy pocos textos: ' + vistos); }
        // El amarillo de la marca nunca toca el blanco ni cubre un fondo de esta pantalla
        for (const el of document.querySelectorAll('.o_za_pm, .o_za_pm *')) {
            const c = getComputedStyle(el);
            if (c.backgroundColor === 'rgb(254, 208, 15)' || c.color === 'rgb(254, 208, 15)' || c.borderLeftColor === 'rgb(254, 208, 15)') {
                throw new Error('El amarillo de la marca no va en esta pantalla: ' + el.className);
            }
        }
        // Plano: sin sombras ni degradados
        for (const el of document.querySelectorAll('.o_za_pm, .o_za_pm *')) {
            const c = getComputedStyle(el);
            if (c.boxShadow !== 'none' || c.backgroundImage.includes('gradient')) { throw new Error('Sistema plano: ' + el.className); }
        }
        sinErrores();
    """

    def test_de_dia_se_lee_con_contraste_aa_y_es_plana(self):
        self.puesta(self.LEIBLE)

    def test_de_noche_se_lee_con_contraste_aa_y_es_azul_medianoche(self):
        self.puesta(self.LEIBLE + """
            const fondo = getComputedStyle(document.querySelector('.o_za_pm')).backgroundColor;
            const luzFondo = luz(fondo);
            if (luzFondo > 0.1) { throw new Error('De noche el fondo debía ser oscuro: ' + fondo); }
            const tarjeta = getComputedStyle(item('personas')).backgroundColor;
            if (luz(tarjeta) > 0.1) { throw new Error('De noche la tarjeta debía ser oscura: ' + tarjeta); }
        """, cookies={'color_scheme': 'dark'})


@tagged('post_install', '-at_install')
class TestElAvisoEnLaPantallaDeTrabajo(PuestaCase):

    def test_gerencia_ve_el_aviso_con_enlace_y_se_puede_ocultar(self):
        self.cliente('Cliente del aviso', persona=self.persona)
        self.puesta("""
            await verTodos();   // Gerencia abre en «Míos» y no tiene casos suyos
            await esperar(() => tarjetas().length === 1, 'la tarjeta');
            const aviso = await esperar(() => document.querySelector('.o_za_aviso_puesta'), 'el aviso de la puesta en marcha');
            if (!/Te falt(a|an) \\d+ cosas? para que la Zona funcione del todo/.test(texto(aviso))) { throw new Error('Aviso: ' + texto(aviso)); }
            if (!visible(aviso.querySelector('.o_za_aviso_puesta_ver'))) { throw new Error('Falta el enlace'); }
            // Ocultar lo quita (por ahora)
            aviso.querySelector('.o_za_aviso_puesta_ocultar').click();
            await esperar(() => !document.querySelector('.o_za_aviso_puesta'), 'que se oculte');
            sinErrores();
        """, url=URL)

    def test_el_enlace_lleva_a_la_pantalla(self):
        self.cliente('Cliente del enlace', persona=self.persona)
        self.puesta("""
            await verTodos();   // Gerencia abre en «Míos» y no tiene casos suyos
            await esperar(() => tarjetas().length === 1, 'la tarjeta');
            const aviso = await esperar(() => document.querySelector('.o_za_aviso_puesta'), 'el aviso');
            aviso.querySelector('.o_za_aviso_puesta_ver').click();
            await esperar(() => document.querySelector('.o_za_pm_resumen'), 'la puesta en marcha');
            sinErrores();
        """, url=URL)

    def test_sin_nada_en_falta_no_hay_aviso_y_la_persona_nunca_lo_ve(self):
        self.cliente('Cliente sin aviso', persona=self.persona)
        self.puesta("""
            await verTodos();   // Gerencia abre en «Míos» y no tiene casos suyos
            await esperar(() => tarjetas().length === 1, 'la tarjeta');
            await esperar(() => za().puesta, 'que llegue la puesta en marcha');
            za().puesta = { ...za().puesta, faltan: 0 };
            await esperar(() => !document.querySelector('.o_za_aviso_puesta'), 'que se quite el aviso con nada en falta');
            sinErrores();
        """, url=URL)
        self.puesta("""
            await verTodos();   // Gerencia abre en «Míos» y no tiene casos suyos
            await esperar(() => tarjetas().length === 1, 'la tarjeta');
            await pausa(800);
            if (document.querySelector('.o_za_aviso_puesta') || za().puesta) { throw new Error('La persona no ve la puesta en marcha'); }
            sinErrores();
        """, login=PERSONA, url=URL)

    def test_si_la_puesta_falla_la_pantalla_de_trabajo_sigue_sin_aviso(self):
        self.cliente('Cliente sin puesta', persona=self.persona)
        def rota(_self):
            raise RuntimeError('se rompió')
        # La falla es a propósito: el servidor deja una línea ERROR en «odoo.http» y scripts/test.sh la contaría como un fallo.
        with patch.object(type(self.Caso), 'za_puesta_en_marcha', api.model(rota)), mute_logger('odoo.http'):
            self.puesta("""
                await verTodos();   // Gerencia abre en «Míos» y no tiene casos suyos
                await esperar(() => tarjetas().length === 1, 'la tarjeta');
                await pausa(800);
                if (document.querySelector('.o_za_aviso_puesta')) { throw new Error('Sin datos no hay aviso'); }
                sinErrores();
            """, url=URL)


@tagged('post_install', '-at_install')
class TestCapturasDeLaPuesta(PuestaCase):
    """Deja las fotos de la pantalla para que la dueña la vea. Sin ``ZA_CAPTURAS_DIR`` no hace nada (no prueba nada)."""

    def test_capturas(self):
        if not os.environ.get('ZA_CAPTURAS_DIR'):
            self.skipTest('Sin ZA_CAPTURAS_DIR: no se hacen capturas.')
        for tema, cookies in (('claro', None), ('noche', {'color_scheme': 'dark'})):
            for nombre, ancho, alto, movil in (('escritorio_1366', 1366, 2200, False), ('celular_390', 390, 4200, True)):
                with con_pantalla(f'despues_puesta_{nombre}_{tema}', ancho, alto, movil=movil):
                    self.puesta('await abrirPuesta();\nawait abrirTodo();\nawait pausa(500);', cookies=cookies)
