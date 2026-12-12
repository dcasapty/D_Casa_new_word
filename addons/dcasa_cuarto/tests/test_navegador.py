# ruff: noqa: E501 — el recorrido es JavaScript dentro de una cadena; sus líneas no se parten
"""«Previsualiza tu cuarto» en un navegador de verdad (static/src/js/cuarto.js), como lo usa un cliente en el celular.

La IA y Turnstile se simulan dentro de la página (``fetch`` y ``window.turnstile``): nada sale a internet ni se gasta.
Cubre lo que la auditoría de diseño y experiencia (2026-12-09) encontró, y lo que las pruebas del servidor no pueden
ver: que el navegador sí mande el token de Turnstile con su acción, que elegir una cama cierre la lista, que el botón
diga qué falta, que los mensajes traigan el enlace de WhatsApp, y que un corte de red retome la misma vista sin gastar
otra."""
from odoo.tests import HttpCase, tagged

CODIGO = """
(async () => {
    const esperar = async (fn, que, intentos = 150) => {
        for (let i = 0; i < intentos; i++) {
            const r = fn();
            if (r) { return r; }
            await new Promise((ok) => setTimeout(ok, 100));
        }
        throw new Error('No pasó: ' + que);
    };
    const $ = (s) => document.querySelector(s);
    const visible = (s) => { const el = $(s); return el && !el.hidden; };
    const aviso = () => $('.o_dcasa_cuarto_aviso_general');

    // --- llamadas simuladas ---------------------------------------------------------------------------
    const llamadas = [];
    let guion = [];
    const fetchOriginal = window.fetch.bind(window);
    window.fetch = async (url, init) => {
        const ruta = String(url);
        if (!ruta.includes('/previsualiza-tu-cuarto/')) { return fetchOriginal(url, init); }
        const campos = Object.fromEntries([...(init.body || new FormData()).entries()]);
        llamadas.push({ ruta, campos });
        const paso = guion.shift();
        if (!paso) { throw new Error('Llamada inesperada a ' + ruta); }
        if (paso === 'sin_red') { throw new TypeError('Failed to fetch'); }
        if (paso === 'pagina_de_error') { return new Response('<html>502 Bad Gateway</html>', { status: 502, headers: { 'Content-Type': 'text/html' } }); }
        return new Response(JSON.stringify(paso), { headers: { 'Content-Type': 'application/json' } });
    };
    let accion = null;
    window.turnstile = { render: (el, op) => { accion = op.action; setTimeout(() => op.callback('token-123'), 20); } };

    // --- 1. Llega con la cama elegida (desde la ficha): la lista no estorba ---------------------------
    await esperar(() => $('.o_dcasa_cuarto_form[data-listo]'), 'el formulario');
    if (!visible('.o_dcasa_cuarto_elegida')) { throw new Error('No se ve la cama elegida'); }
    if (visible('.o_dcasa_cuarto_lista')) { throw new Error('La lista llegó abierta con la cama ya elegida'); }

    // --- 2. El botón siempre se toca y dice qué falta -------------------------------------------------
    const enviar = $('.o_dcasa_cuarto_enviar');
    if (enviar.disabled) { throw new Error('El botón está apagado sin decir por qué'); }
    enviar.click();
    await esperar(() => visible('.o_dcasa_cuarto_aviso_general'), 'el aviso de lo que falta');
    if (!/Te falta subir la foto de tu cuarto y marcar la casilla/.test(aviso().textContent)) {
        throw new Error('El aviso no dice qué falta: ' + aviso().textContent);
    }
    if (llamadas.length) { throw new Error('Se llamó al servidor sin foto'); }
    if (!$('.o_dcasa_cuarto_paso_foto').classList.contains('o_dcasa_cuarto_falta')) { throw new Error('El paso 2 no dice que falta'); }
    if ($('.o_dcasa_cuarto_paso_cama').classList.contains('o_dcasa_cuarto_falta')) { throw new Error('Marca como faltante la cama ya elegida'); }
    if (document.activeElement !== $('.o_dcasa_cuarto_paso_foto')) { throw new Error('No llevó al primer paso que falta'); }

    // --- 2b. Un archivo que el navegador no puede mostrar no pasa por «tu foto» ------------------------
    const rota = document.querySelectorAll('.o_dcasa_cuarto_archivo')[1];
    const dtRota = new DataTransfer();
    dtRota.items.add(new File([new Uint8Array([0xff, 0xd8, 0xff, 1, 2, 3, 4, 5])], 'rota.jpg', { type: 'image/jpeg' }));
    rota.files = dtRota.files;
    rota.dispatchEvent(new Event('change', { bubbles: true }));
    await esperar(() => visible('.o_dcasa_cuarto_aviso_foto'), 'el aviso de foto que no abre');
    if (visible('.o_dcasa_cuarto_vista_caja')) { throw new Error('Una foto rota se mostró como «tu foto»'); }

    // --- 3. Cambiar cama abre la lista; elegir otra la cierra y muestra su nombre ----------------------
    $('.o_dcasa_cuarto_cambiar').click();
    if (!visible('.o_dcasa_cuarto_lista')) { throw new Error('«Cambiar cama» no abrió la lista'); }
    const otra = [...document.querySelectorAll('.o_dcasa_cuarto_carta')].find((c) => c.dataset.nombre === 'OTRA_CAMA');
    otra.querySelector('label').click();
    await esperar(() => visible('.o_dcasa_cuarto_elegida') && !visible('.o_dcasa_cuarto_lista'), 'que la lista se cierre');
    if ($('.o_dcasa_cuarto_elegida_nombre').textContent !== 'OTRA_CAMA') { throw new Error('No se ve la cama elegida'); }
    if (!new URL(location.href).searchParams.get('producto')) { throw new Error('Atrás no volvería con la cama elegida'); }

    // --- 4. La foto (un JPEG hecho aquí) --------------------------------------------------------------
    const lienzo = document.createElement('canvas');
    lienzo.width = 800; lienzo.height = 600;
    const ctx = lienzo.getContext('2d');
    ctx.fillStyle = '#c8cdd2'; ctx.fillRect(0, 0, 800, 600);
    ctx.fillStyle = '#967a5a'; ctx.fillRect(0, 420, 800, 180);
    const blob = await new Promise((ok) => lienzo.toBlob(ok, 'image/jpeg', 0.9));
    const entrada = document.querySelectorAll('.o_dcasa_cuarto_archivo')[1];
    const dt = new DataTransfer();
    dt.items.add(new File([blob], 'cuarto.jpg', { type: 'image/jpeg' }));
    entrada.files = dt.files;
    entrada.dispatchEvent(new Event('change', { bubbles: true }));
    await esperar(() => visible('.o_dcasa_cuarto_vista_caja') && $('.o_dcasa_cuarto_vista').src.startsWith('data:'), 'la vista de la foto');
    if ($('.o_dcasa_cuarto_paso_foto').classList.contains('o_dcasa_cuarto_falta')) { throw new Error('Sigue diciendo que falta la foto'); }
    $('input[name="consentimiento"]').click();

    // --- 5. Enviar: Turnstile con su acción; el mensaje trae el enlace de WhatsApp --------------------
    guion = [{ estado: 'limite', mensaje: 'Hoy ya usaste todas tus vistas previas. Vuelve mañana o escríbenos por WhatsApp y te ayudamos.' }];
    enviar.click();
    await esperar(() => visible('.o_dcasa_cuarto_aviso_general') && /Hoy ya usaste/.test(aviso().textContent), 'el aviso del límite');
    const generar = llamadas.at(-1);
    if (!generar.ruta.endsWith('/generar')) { throw new Error('No llamó a /generar'); }
    if (generar.campos.turnstile_captcha !== 'token-123') { throw new Error('El navegador no mandó el token de Turnstile'); }
    if (accion !== 'previsualiza_cuarto') { throw new Error('Turnstile sin la acción previsualiza_cuarto: ' + accion); }
    if (!generar.campos.foto || generar.campos.producto !== 'OTRA_ID') { throw new Error('Faltan la foto o la cama'); }
    if (!aviso().querySelector('a[href*="whatsapp"]')) { throw new Error('El mensaje no trae el enlace de WhatsApp'); }
    if ($('.o_dcasa_cuarto_cargando')) { throw new Error('La capa de espera se quedó puesta'); }
    if ($('#wrapwrap').hasAttribute('inert')) { throw new Error('La página quedó bloqueada'); }
    if (document.activeElement !== aviso()) { throw new Error('El mensaje no recibió el foco'); }

    // --- 6. Se corta la red en el segundo intento: el siguiente toque retoma la misma vista ------------
    guion = [{ estado: 'reintentar', clave: 'clave-pendiente' }, 'sin_red'];
    enviar.click();
    await esperar(() => /No pudimos conectarnos/.test(aviso().textContent), 'el aviso de sin red');
    const antes = llamadas.length;
    guion = [{ estado: 'no_fiel', mensaje: 'No logramos una imagen que se vea bien con esta foto.' }];
    enviar.click();
    await esperar(() => /No logramos/.test(aviso().textContent), 'el resultado del intento retomado');
    const retomada = llamadas.slice(antes);
    if (retomada.length !== 1 || !retomada[0].ruta.endsWith('/reintentar') || retomada[0].campos.clave !== 'clave-pendiente') {
        throw new Error('No retomó la misma vista: ' + JSON.stringify(retomada.map((l) => l.ruta)));
    }

    // --- 6a. El segundo intento choca con «mucha gente»: el próximo toque retoma la misma vista, no gasta otra -----
    guion = [{ estado: 'reintentar', clave: 'clave-ocupada' }, { estado: 'ocupado', mensaje: 'Hay mucha gente probando ahora mismo.' }];
    enviar.click();
    await esperar(() => /mucha gente/.test(aviso().textContent), 'el aviso de mucha gente');
    const antesOcupado = llamadas.length;
    guion = [{ estado: 'no_fiel', mensaje: 'No logramos una imagen que se vea bien con esta foto.' }];
    enviar.click();
    await esperar(() => /No logramos/.test(aviso().textContent), 'el intento retomado tras «mucha gente»');
    const trasOcupado = llamadas.slice(antesOcupado);
    if (trasOcupado.length !== 1 || !trasOcupado[0].ruta.endsWith('/reintentar') || trasOcupado[0].campos.clave !== 'clave-ocupada') {
        throw new Error('Tras «mucha gente» gastó una vista nueva: ' + JSON.stringify(trasOcupado.map((l) => l.ruta)));
    }

    // --- 6b. Llega una página de error (servidor o Cloudflare): la red sí funcionó, no se culpa al internet -----
    guion = ['pagina_de_error'];
    enviar.click();
    await esperar(() => /Ahora no podemos/.test(aviso().textContent), 'el aviso de que ahora no se puede');
    if (/Revisa tu internet/.test(aviso().textContent)) { throw new Error('Culpa al internet de una página de error'); }

    // --- 7. «Cancelar» en la espera ---------------------------------------------------------------------
    window.fetch = (url, init) => String(url).includes('/previsualiza-tu-cuarto/')
        ? new Promise((_ok, mal) => init.signal.addEventListener('abort', () => mal(new DOMException('cortado', 'AbortError'))))
        : fetchOriginal(url, init);
    enviar.click();
    const cancelar = await esperar(() => $('.o_dcasa_cuarto_cancelar'), 'el botón Cancelar');
    if (document.activeElement !== cancelar) { throw new Error('El foco no entró a la espera'); }
    if (!$('#wrapwrap').hasAttribute('inert')) { throw new Error('El encabezado y el pie se pueden tocar durante la espera'); }
    cancelar.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true }));
    await esperar(() => /Cancelaste/.test(aviso().textContent), 'el aviso de cancelado');
    console.log('test successful');
})();
"""


@tagged('post_install', '-at_install')
class TestCuartoEnElNavegador(HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        categoria = cls.env.ref('website_dcasa.public_category_recamaras')
        Producto = cls.env['product.template'].sudo()
        valores = {'list_price': 100.0, 'sale_ok': True, 'is_published': True,
                   'public_categ_ids': [(6, 0, categoria.ids)], 'dcasa_cuarto_apto': True}
        cls.cama = Producto.create(dict(valores, name='CAMA NAVEGADOR UNO'))
        cls.otra = Producto.create(dict(valores, name='CAMA NAVEGADOR DOS'))
        Param = cls.env['ir.config_parameter'].sudo()
        Param.set_param('dcasa_cuarto.modo', 'publico')
        Param.set_param('cf.turnstile_site_key', 'clave-publica-de-prueba')
        Param.set_param('cf.turnstile_secret_key', 'clave-secreta-de-prueba')

    def test_el_recorrido_del_cliente_en_el_celular(self):
        codigo = CODIGO.replace('OTRA_CAMA', self.otra._dcasa_nombre_cliente()).replace('OTRA_ID', str(self.otra.id))
        self.browser_js(f'/previsualiza-tu-cuarto?producto={self.cama.id}', codigo, timeout=120)


CODIGO_MUCHAS = """
(async () => {
    const esperar = async (fn, que) => {
        for (let i = 0; i < 150; i++) { const r = fn(); if (r) { return r; } await new Promise((ok) => setTimeout(ok, 100)); }
        throw new Error('No pasó: ' + que);
    };
    await esperar(() => document.querySelector('.o_dcasa_cuarto_form[data-listo]'), 'el formulario');
    const cartas = () => [...document.querySelectorAll('.o_dcasa_cuarto_carta')];
    const vistas = () => cartas().filter((c) => !c.hidden).length;
    const mas = document.querySelector('.o_dcasa_cuarto_ver_mas');
    if (vistas() !== 8) { throw new Error('Sin buscar deben verse 8 camas, se ven ' + vistas()); }
    if (mas.hidden || !/Ver más camas \\(\\d+\\)/.test(mas.textContent)) { throw new Error('Falta «Ver más camas»: ' + mas.textContent); }
    const faltan = Number(mas.textContent.match(/\\((\\d+)\\)/)[1]);
    if (faltan !== cartas().length - 8) { throw new Error('«Ver más» cuenta mal: ' + faltan); }
    // Buscar mira todas, no solo las 8 de arriba
    const buscar = document.querySelector('.o_dcasa_cuarto_buscar');
    buscar.value = 'MUCHAS 11';
    buscar.dispatchEvent(new Event('input', { bubbles: true }));
    await esperar(() => vistas() === 1 && mas.hidden, 'que la búsqueda encuentre la cama 11');
    buscar.value = '';
    buscar.dispatchEvent(new Event('input', { bubbles: true }));
    await esperar(() => vistas() === 8, 'volver a las 8');
    mas.click();
    await esperar(() => vistas() === cartas().length && mas.hidden, 'ver todas');
    // Con flechas se recorren las camas sin que la lista se cierre; Enter confirma.
    const grid = document.querySelector('.o_dcasa_cuarto_grid');
    const radios = cartas().map((c) => c.querySelector('input'));
    radios[0].focus();
    radios[0].dispatchEvent(new KeyboardEvent('keydown', { key: 'ArrowRight', bubbles: true }));
    radios[1].checked = true;
    radios[1].dispatchEvent(new Event('change', { bubbles: true }));
    await new Promise((ok) => setTimeout(ok, 50));
    if (document.querySelector('.o_dcasa_cuarto_lista').hidden) { throw new Error('Una flecha cerró la lista'); }
    radios[1].dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter', bubbles: true, cancelable: true }));
    await esperar(() => document.querySelector('.o_dcasa_cuarto_lista').hidden, 'que Enter confirme la cama');
    if (document.querySelector('.o_dcasa_cuarto_elegida_nombre').textContent !== cartas()[1].dataset.nombre) { throw new Error('Enter no eligió la cama marcada'); }
    if (grid.getAttribute('role') !== 'radiogroup') { throw new Error('La lista no es un grupo de opciones'); }
    console.log('test successful');
})();
"""


@tagged('post_install', '-at_install')
class TestMuchasCamasEnElNavegador(HttpCase):
    """Con todo el catálogo, el paso 2 quedaba a decenas de pantallas: se ven 8 y «Ver más camas». Auditoría final."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        categoria = cls.env.ref('website_dcasa.public_category_recamaras')
        cls.env['product.template'].sudo().create([{
            'name': f'CAMA MUCHAS {n}', 'list_price': 100.0, 'sale_ok': True, 'is_published': True,
            'public_categ_ids': [(6, 0, categoria.ids)], 'dcasa_cuarto_apto': True} for n in range(1, 13)])
        cls.env['ir.config_parameter'].sudo().set_param('dcasa_cuarto.modo', 'publico')

    def test_se_ven_ocho_y_ver_mas_muestra_el_resto(self):
        self.browser_js('/previsualiza-tu-cuarto', CODIGO_MUCHAS, timeout=60)


CODIGO_RESULTADO = """
(async () => {
    const esperar = async (fn, que) => {
        for (let i = 0; i < 150; i++) { const r = fn(); if (r) { return r; } await new Promise((ok) => setTimeout(ok, 100)); }
        throw new Error('No pasó: ' + que);
    };
    const imagen = document.querySelector('.o_dcasa_cuarto_despues img');
    await esperar(() => imagen.complete && imagen.naturalWidth, 'la imagen del resultado');
    await new Promise((ok) => setTimeout(ok, 300));
    const caja = (s) => document.querySelector(s).getBoundingClientRect();
    const img = caja('.o_dcasa_cuarto_despues img');
    const titulo = caja('.o_dcasa_cuarto_pagina h1');
    const precio = caja('.o_dcasa_cuarto_resultado_precio');
    const principal = caja('.o_dcasa_cuarto_principal');   // «Agregar al carrito»: el botón lleno (WhatsApp es secundario)
    const ia = caja('.o_dcasa_cuarto_ia');
    const alto = window.innerHeight;
    if (DOS_COLUMNAS) {
        if (!(img.right <= principal.left && img.right <= titulo.left)) { throw new Error('En pantalla ancha la imagen no queda a la izquierda del texto'); }
        if (principal.bottom > alto) { throw new Error('En pantalla ancha «Agregar al carrito» queda fuera de la pantalla: ' + principal.bottom + ' > ' + alto); }
        if (img.bottom > alto + 1) { throw new Error('La imagen no cabe entera: ' + img.bottom + ' > ' + alto); }
        if (precio.top - titulo.bottom > 80) { throw new Error('Hueco entre el título y el precio: ' + (precio.top - titulo.bottom)); }
    } else {
        if (!(titulo.bottom <= img.top && precio.bottom <= img.top)) { throw new Error('En el celular el título y el precio no van sobre la imagen'); }
        if (!(img.bottom <= ia.top && ia.bottom <= principal.top)) { throw new Error('En el celular el orden no es imagen, aviso, Agregar al carrito'); }
        if (img.width < window.innerWidth * 0.8) { throw new Error('En el celular la imagen no ocupa el ancho'); }
    }
    console.log('test successful');
})();
"""


@tagged('post_install', '-at_install')
class TestResultadoEnComputadora(HttpCase):
    """El resultado a dos columnas desde 768 px (la dueña, 2026-12-10): imagen a la izquierda, entera, y a la derecha el
    título, el precio y el botón principal («Agregar al carrito») sin bajar. Antes, la imagen quedaba angosta en un recuadro ancho y WhatsApp debajo."""
    browser_size = '1366x768'
    dos_columnas = True

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        import io

        from PIL import Image, ImageDraw
        categoria = cls.env.ref('website_dcasa.public_category_recamaras')
        cls.cama = cls.env['product.template'].sudo().create({
            'name': 'CAMA RESULTADO', 'list_price': 100.0, 'sale_ok': True, 'is_published': True,
            'public_categ_ids': [(6, 0, categoria.ids)], 'dcasa_cuarto_apto': True})
        cls.env['ir.config_parameter'].sudo().set_param('dcasa_cuarto.modo', 'publico')
        uso = cls.env['dcasa.cuarto.uso'].sudo().create({
            'token': 'resultado-en-pantalla', 'resultado': 'listo', 'producto_id': cls.cama.id})
        foto = Image.new('RGB', (900, 1200), (200, 205, 210))   # vertical, como la de un celular
        ImageDraw.Draw(foto).rectangle([200, 700, 700, 1000], fill=(120, 70, 30))
        crudo = io.BytesIO()
        foto.save(crudo, 'JPEG')
        cls.env['dcasa.cuarto.imagen'].sudo().create({
            'uso_id': uso.id, 'tipo': 'despues', 'mime': 'image/jpeg', 'donde': 'db', 'datos': crudo.getvalue(),
            'vence_en': '2099-01-01 00:00:00'})

    def test_el_resultado_se_acomoda_a_la_pantalla(self):
        codigo = CODIGO_RESULTADO.replace('DOS_COLUMNAS', 'true' if self.dos_columnas else 'false')
        self.browser_js('/previsualiza-tu-cuarto/resultado/resultado-en-pantalla', codigo, timeout=60)


@tagged('post_install', '-at_install')
class TestResultadoEnTablet(TestResultadoEnComputadora):
    allow_inherited_tests_method = True   # Odoo solo corre las pruebas heredadas con esto
    browser_size = '810x1080'
    dos_columnas = True


@tagged('post_install', '-at_install')
class TestResultadoEnCelular(TestResultadoEnComputadora):
    allow_inherited_tests_method = True   # Odoo solo corre las pruebas heredadas con esto
    browser_size = '390x844'
    touch_enabled = True
    dos_columnas = False


CODIGO_AGREGAR = """
(async () => {
    const forma = document.querySelector('.o_dcasa_cuarto_agregar');
    const boton = forma && forma.querySelector('button[type="submit"]');
    if (!boton) { throw new Error('No está el botón «Agregar al carrito»'); }
    if (boton.textContent.trim() !== 'Agregar al carrito') { throw new Error('Texto del botón: ' + boton.textContent); }
    // No se envía de verdad (la prueba solo mira el botón): se frena el envío y se espera a que la interacción esté lista.
    forma.addEventListener('submit', (ev) => ev.preventDefault());
    for (let i = 0; i < 40 && !boton.disabled; i++) {
        boton.click();
        await new Promise((ok) => setTimeout(ok, 150));
    }
    if (!boton.disabled) { throw new Error('El botón no se bloqueó al tocarlo'); }
    if (boton.textContent.trim() !== 'Agregando…') { throw new Error('Texto al enviar: ' + boton.textContent); }
    if (boton.getAttribute('aria-busy') !== 'true') { throw new Error('Falta aria-busy'); }
    console.log('test successful');
})();
"""


@tagged('post_install', '-at_install')
class TestAgregarAlCarritoEnElNavegador(TestResultadoEnComputadora):
    """«Agregar al carrito» (el botón principal del resultado): al tocarlo se bloquea (un segundo toque no puede sumar otra unidad). Hereda solo
    la vista de prueba de la clase de arriba (sin la bandera ``allow_inherited_tests_method``, no repite sus pruebas)."""

    def test_el_boton_se_bloquea_al_tocarlo(self):
        self.browser_js('/previsualiza-tu-cuarto/resultado/resultado-en-pantalla', CODIGO_AGREGAR, timeout=60)
