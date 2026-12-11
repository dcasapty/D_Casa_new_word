"""El correo libre y «tus puntos» en el navegador, como los usa el equipo de marketing (pedido de la dueña, 2026-12-03).

* El formulario del correo libre: sin productos ni IA; se escribe el texto, se pone un dato de la persona tocando su
  chip, se sube UNA imagen (y pide decir qué se ve), se elige el botón y «Previsualizar» muestra el correo con datos de
  ejemplo, y lo dice.
* **EL SCROLL** (la regla de siempre): la pantalla baja de verdad y, en el celular, sin scroll de lado.
* «Nueva campaña» ofrece los tres tipos; «Tus puntos» deja el borrador para los socios con puntos."""
from odoo.addons.dcasa_contactos.tests.test_fijo_y_copiar_navegador import COMUN
from odoo.tests import HttpCase, tagged

from .comun import CamilaComun
from .test_navegador import DIALOGO_CON_SCROLL

ESCRIBIR = """
    const escribir = (elemento, valor) => {
        elemento.value = valor;
        elemento.dispatchEvent(new Event('input', { bubbles: true }));
    };
    const guardado = async () => {
        await esperar(() => !document.querySelector('.o_camila_guardar').disabled, 'que se pueda guardar');
        document.querySelector('.o_camila_guardar').click();
        await esperar(() => document.querySelector('.o_camila_guardar').disabled
                            && !document.querySelector('.o_camila_previsualizar').disabled, 'que se guarde');
    };
    // Lo que se guarda al tocarlo (el botón del correo): un respiro para que la pantalla se ponga «ocupada» y luego,
    // a que termine.
    const reposo = async (que) => {
        await new Promise((ok) => setTimeout(ok, 120));
        await esperar(() => document.querySelector('.o_camila_guardar').disabled
                            && !document.querySelector('.o_camila_previsualizar').disabled, que);
    };
"""

FORMULARIO = """
    const pantalla = await esperar(() => document.querySelector('.o_action.o_camila'), 'la pantalla de Camila');
    const texto = await esperar(() => document.querySelector('textarea.o_camila_texto_libre'), 'el texto del correo');
    sinErrores();
    // Un correo libre no lleva productos, ni idea para la IA, ni «Volver a armar».
    for (const sobra of ['.o_camila_productos', '.o_camila_idea', '.o_camila_ia_asunto', '.o_camila_rearmar',
                         '.o_camila_agregar']) {
        if (document.querySelector(sobra)) { throw new Error('En un correo libre sobra ' + sobra); }
    }
    if (!document.querySelector('.o_camila_detalle').textContent.includes('Correo libre')) {
        throw new Error('No dice que es un correo libre');
    }
    if (!document.querySelector('.o_camila_pestana .o_camila_pestana_detalle').textContent.includes('Correo libre')) {
        throw new Error('La pestaña no dice qué tipo de correo es');
    }
    // EL SCROLL: la pantalla baja con la rueda y con el dedo y llega abajo; sin scroll de lado.
    const desborde = getComputedStyle(pantalla).overflowY;
    if (!['auto', 'scroll'].includes(desborde)) { throw new Error('Camila no baja con scroll: ' + desborde); }
    if (pantalla.scrollHeight <= pantalla.clientHeight + 50) {
        throw new Error('La pantalla no es más alta que la ventana: no se puede probar el scroll');
    }
    pantalla.scrollTop = 100000;
    await new Promise((ok) => setTimeout(ok, 150));
    if (pantalla.scrollTop < 50) { throw new Error('Camila no baja con scroll'); }
    if (document.querySelector('.o_camila_pie_ajuste').getBoundingClientRect().bottom > window.innerHeight + 2) {
        throw new Error('Abajo del todo, lo último sigue cortado');
    }
    pantalla.scrollTop = 0;
    sinScrollDeLado();
"""

EDITAR = """
    // El texto: se escribe y, al tocar el chip de un dato, queda puesto donde estaba el cursor.
    escribir(texto, 'Hola :');
    texto.setSelectionRange(5, 5);
    document.querySelector('.o_camila_campo[data-campo="nombre"]').click();
    await esperar(() => texto.value === 'Hola {nombre}:', 'el dato de la persona donde estaba el cursor');
    escribir(texto, texto.value + '\\n\\nTe esperamos este mes con **ideas para tu sala**.');
    const respaldo = await esperar(() => document.querySelector('input.o_camila_si_falta'),
                                   '«Si no sabemos su nombre»');
    escribir(respaldo, 'vecino');
    escribir(document.querySelector('input.o_camila_titulo_libre'), 'Renueva tu sala');
    await guardado();
    await esperar(() => document.querySelector('.o_camila_nota_datos'), 'la nota de los datos de cada persona');
    // La imagen: se sube una (un PNG hecho aquí mismo) y pide decir qué se ve.
    if (document.querySelector('.o_camila_imagen_mini')) { throw new Error('Tenía imagen sin haberla subido'); }
    const lienzo = document.createElement('canvas');
    lienzo.width = 1000; lienzo.height = 500;
    const pincel = lienzo.getContext('2d');
    pincel.fillStyle = '#1340B1'; pincel.fillRect(0, 0, 1000, 500);
    const blob = await new Promise((ok) => lienzo.toBlob(ok, 'image/png'));
    const archivos = new DataTransfer();
    archivos.items.add(new File([blob], 'sala.png', { type: 'image/png' }));
    const entrada = document.querySelector('input.o_camila_imagen_archivo');
    entrada.files = archivos.files;
    entrada.dispatchEvent(new Event('change', { bubbles: true }));
    const mini = await esperar(() => document.querySelector('img.o_camila_imagen_mini'), 'la imagen subida');
    await esperar(() => mini.complete && mini.naturalWidth === 1000, 'que la imagen se vea (la sirve su ruta pública)');
    const bloqueos = () => (document.querySelector('.o_camila_bloqueos') || { textContent: '' }).textContent;
    await esperar(() => bloqueos().includes('qué se ve en la imagen'), 'que pida la descripción de la imagen');
    escribir(await esperar(() => document.querySelector('input.o_camila_imagen_alt'), 'la descripción'),
             'Una pared azul');
    await guardado();
    await esperar(() => !bloqueos().includes('qué se ve en la imagen'), 'que ya no pida la descripción');
    // El botón: sin botón y de vuelta a WhatsApp (se guarda al tocarlo).
    document.querySelector('input.o_camila_boton_tipo_ninguno').click();
    await reposo('que quede sin botón');
    if (!document.querySelector('input.o_camila_boton_tipo_ninguno').checked) { throw new Error('No quedó sin botón'); }
    document.querySelector('input.o_camila_boton_tipo_enlace').click();
    await esperar(() => document.querySelector('input.o_camila_boton_url'), 'los campos del enlace');
    escribir(document.querySelector('input.o_camila_boton_texto'), 'Ver la tienda');
    escribir(document.querySelector('input.o_camila_boton_url'), '/shop');
    await guardado();
    sinErrores();
    // «Previsualizar»: el correo con la imagen, el texto y el botón; los datos de la persona son de ejemplo, y lo dice.
    document.querySelector('.o_camila_previsualizar').click();
    const previa = await dialogoBaja('.o_camila_dialogo_previa', 'Previsualizar');
    if (!previa.querySelector('.o_camila_previa_ejemplo').textContent.includes('son de ejemplo')) {
        throw new Error('La vista previa no dice que los datos son de ejemplo');
    }
    const marco = await esperar(() => previa.querySelector('iframe.o_camila_previa_correo'), 'el correo');
    const correo = await esperar(() => marco.contentDocument
                                       && marco.contentDocument.querySelector('.o_camila_texto_libre')
                                       && marco.contentDocument, 'el texto dentro del correo');
    const cuerpo = correo.querySelector('.o_camila_texto_libre');
    if (!cuerpo.textContent.includes('Hola Ana:')
            || cuerpo.querySelector('strong').textContent !== 'ideas para tu sala') {
        throw new Error('El correo no trae el texto: ' + cuerpo.textContent);
    }
    if (correo.querySelector('h1').textContent.trim() !== 'Renueva tu sala') { throw new Error('Falta el título'); }
    if (correo.querySelector('img.o_camila_imagen_libre').getAttribute('alt') !== 'Una pared azul') {
        throw new Error('La imagen del correo no lleva su descripción');
    }
    if (correo.querySelector('.o_camila_boton_enlace a').textContent.trim() !== 'Ver la tienda') {
        throw new Error('Falta el botón con enlace');
    }
    if (!correo.querySelector('a.o_camila_baja')) { throw new Error('Falta «Date de baja aquí»'); }
    previa.querySelector('.o_camila_ver_computadora').click();
    await esperar(() => previa.querySelector('.o_camila_marco_computadora'), 'la vista de computadora');
    previa.querySelector('.o_camila_ver_celular').click();
    await esperar(() => previa.querySelector('.o_camila_marco_celular'), 'la vista de celular');
    await cerrarDialogo();
    // A cuántos les llega, antes de aprobar (a quién va se calcula aparte: no hace esperar el clic, 2026-12-11).
    await esperar(() => document.querySelector('.o_camila_publico_n')
                        && !document.querySelector('.o_camila_calculando'), 'que termine de contar a quién va');
    if (document.querySelector('.o_camila_publico_n').textContent.trim() !== '2') {
        throw new Error('No dice a cuántos les llegaría');
    }
    if (!document.querySelector('.o_camila_enviar').textContent.includes('Enviar a 2 clientes')) {
        throw new Error('El botón no dice a cuántos se envía');
    }
"""

NUEVA_DE_PUNTOS = """
    await esperar(() => document.querySelector('.o_action.o_camila .o_camila_nueva'), 'la pantalla de Camila');
    document.querySelector('.o_camila_nueva').click();
    const nueva = await dialogoBaja('.o_camila_dialogo_nueva', 'Nueva campaña');
    const tipos = [...nueva.querySelectorAll('.o_camila_tipo')].map((boton) => boton.dataset.tipo);
    if (tipos.join(',') !== 'productos,libre,puntos') { throw new Error('Faltan tipos de correo: ' + tipos); }
    if (!nueva.querySelector('.o_camila_tema')) { throw new Error('Con productos, faltan los temas de siempre'); }
    nueva.querySelector('.o_camila_tipo[data-tipo="libre"]').click();
    await esperar(() => nueva.querySelector('.o_camila_nueva_ayuda_libre') && !nueva.querySelector('.o_camila_tema'),
                  'la ayuda del correo libre, sin los temas de productos');
    nueva.querySelector('.o_camila_tipo[data-tipo="puntos"]').click();
    await esperar(() => nueva.querySelector('.o_camila_nueva_ayuda_puntos'), 'la ayuda de «tus puntos»');
    sinScrollDeLado();
    const crear = nueva.querySelector('.o_camila_nueva_crear');
    if (crear.textContent.trim() !== 'Crear el borrador' || crear.disabled) { throw new Error('No deja crearlo'); }
    crear.click();
    const texto = await esperar(() => document.querySelector('textarea.o_camila_texto_libre'), 'el borrador nuevo');
    await esperar(() => !document.querySelector('.o_camila_dialogo_nueva'), 'que se cierre «Nueva campaña»');
    if (!texto.value.startsWith('Hola {nombre}:')) { throw new Error('No trae el texto de fábrica: ' + texto.value); }
    if (!document.querySelector('.o_camila_detalle').textContent.includes('Tus puntos')) {
        throw new Error('No dice que es «tus puntos»');
    }
    // El borrador aparece al instante; a quién va llega enseguida, aparte (2026-12-11).
    await esperar(() => document.querySelector('.o_camila_publico_n')
                        && !document.querySelector('.o_camila_calculando'), 'que termine de contar a quién va');
    const elegido = document.querySelector('.o_camila_chip.o_activa[data-chip]');
    if (!elegido || elegido.dataset.chip !== 'para_premio') {
        throw new Error('No va a los socios que pueden usar sus puntos');
    }
    if (document.querySelector('.o_camila_publico_n').textContent.trim() !== '1') {
        throw new Error('Le llegaría a ' + document.querySelector('.o_camila_publico_n').textContent);
    }
    if (!document.querySelector('.o_camila_publico_puntos').textContent.includes('900')) {
        throw new Error('No dice entre cuánto y cuánto van los puntos');
    }
    sinScrollDeLado();
    // La vista previa lleva la placa de los puntos (con el ejemplo) y baja con su scroll en el celular.
    document.querySelector('.o_camila_previsualizar').click();
    const previa = await dialogoBaja('.o_camila_dialogo_previa', 'Previsualizar');
    const marco = await esperar(() => previa.querySelector('iframe.o_camila_previa_correo'), 'el correo');
    await esperar(() => marco.contentDocument && marco.contentDocument.querySelector('.o_camila_placa_puntos')
                        && marco.contentDocument.querySelector('.o_camila_placa_puntos').textContent.trim() === '1,250',
                  'la placa con los puntos de ejemplo');
    await cerrarDialogo();
"""


@tagged('post_install', '-at_install')
class TestCorreoLibreEnElNavegador(CamilaComun, HttpCase):

    def setUp(self):
        super().setUp()
        self.website.domain = False   # la imagen la sirve este mismo servidor de pruebas
        self.permiso(self.ana, self.beto)
        self.puntos(self.ana, 900)

    def correr(self, cuerpo, url='/odoo/camila', login='zzcm_marketing'):
        codigo = ('(async () => {' + COMUN + DIALOGO_CON_SCROLL + ESCRIBIR + cuerpo
                  + "sinErrores(); console.log('test successful'); })();")
        self.browser_js(url, codigo, ready='odoo.isReady', login=login, timeout=180)

    def test_el_formulario_del_correo_libre(self):
        self.browser_size = '1366x768'
        campana = self.libre(asunto='Algo nuevo para tu sala')
        self.correr(FORMULARIO + EDITAR)
        registro = self.env['dcasa.camila.campana'].browse(campana['id'])
        self.assertEqual(registro.texto, 'Hola {nombre}:\n\nTe esperamos este mes con **ideas para tu sala**.')
        self.assertEqual((registro.titulo, registro.nombre_si_falta, registro.imagen_alt),
                         ('Renueva tu sala', 'vecino', 'Una pared azul'))
        self.assertEqual((registro.imagen_ancho, registro.imagen_alto), (1000, 500))
        self.assertEqual((registro.boton_whatsapp, registro.boton_texto, registro.boton_url),
                         (False, 'Ver la tienda', '/shop'))
        self.assertEqual(registro.estado, 'borrador', 'Nada sale desde el formulario sin aprobar')
        self.assertFalse(self.resend.llamadas)

    def test_en_el_celular_el_formulario_baja_y_sin_scroll_de_lado(self):
        self.browser_size = '390x844'
        self.libre(asunto='Algo nuevo para tu sala', texto='Hola:\n\nTe esperamos.')
        self.correr(FORMULARIO)

    def test_nueva_campana_de_tus_puntos_en_el_celular(self):
        self.browser_size = '390x844'
        self.correr(NUEVA_DE_PUNTOS)
        (campana,) = self.Camila._abiertas()
        self.assertEqual((campana.tipo, campana.publico, campana.estado), ('puntos', 'para_premio', 'borrador'))
        self.assertFalse(self.resend.llamadas)
