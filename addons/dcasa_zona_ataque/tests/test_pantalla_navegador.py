"""La pantalla de trabajo de la Zona en un navegador de verdad (Chromium): la API es la real y los datos son de prueba.

* La cola se pinta con prioridades (los que contestaron arriba), contadores y filtros; «Ver más»; el estado vacío; quien
  no es de la Zona no la ve.
* Abrir un cliente: ficha, chat del QR y lo del oficial (abierto: en gris si se escribe por el QR, como chat de trabajo
  si la ventana está abierta y se escribe por ahí); enviar (el doble clic no sale dos
  veces), programar (la apertura del horario por omisión), un error del servidor (el texto no se pierde), tomar,
  devolver al asistente y descartar.
* El botón rojo con los dos roles; el latido, las cifras del día, el título de la pestaña y el aviso sonoro.
* Las funciones que se enchufan (solo se ven si el servidor trae su método), el celular a 390 px y el modo noche.
"""
from datetime import timedelta

from odoo import fields
from odoo.addons.dcasa_conversaciones.models import crm_reglas as CRM
from odoo.tests import tagged

from ..models.caso_pantalla import proxima_apertura
from .test_pantalla_comun import GERENTE, TEXTO, VENDEDORA, PantallaCase


@tagged('post_install', '-at_install')
class TestLaColaEnElNavegador(PantallaCase):

    def test_la_cola_se_pinta_con_prioridades_filtros_y_contadores(self):
        # Pamela tiene cuatro: una ya contestó (sube al tope), una con cotización, una fría y una que no se puede
        # contactar. Una es de Pilar y otra no es de nadie. Al entrar no hay ningún filtro puesto: ve a los seis
        # (aprobado el 2026-12-22); «Míos» deja los suyos.
        contesto = self.cliente('Carla Contestó', cotizar=True, persona=self.persona)
        self.la_zona_escribe(contesto)
        self.el_cliente_contesta(contesto, 'Hola! Sí la vi, ¿todavía hay en gris?', minutos=3)
        self.cliente('Diego Cotizado', cotizar=True, persona=self.persona)
        self.cliente('Elena Fría', temperatura=CRM.FRIO, persona=self.persona, motivo='sin_seguimiento')
        self.cliente('Fabio No Escribir', temperatura=CRM.TIBIO, persona=self.persona, no_contactar=True)
        self.cliente('Gina De Pilar', persona=self.persona2)
        self.cliente('Hugo Libre', temperatura=CRM.TIBIO, motivo='apartado')
        cola = self.Caso.with_user(self.persona).za_cola()
        conteos = cola['conteos']
        self.assertEqual(cola['total'], 6, 'sin filtros, la persona ve a todos')
        self.assertEqual((conteos['mios'], conteos['todos'], conteos['respondieron'], conteos['libres']), (4, 6, 1, 1))
        codigo = """
            const prendido = (f) => document.querySelector('.o_za_chip[data-filtro=' + f + ']').getAttribute('aria-pressed') === 'true';
            const segmento = (f) => document.querySelector('.o_za_chips .o_za_chip[data-filtro=' + f + ']');
            await esperar(() => tarjetas().length === 6, 'los seis: se abre sin filtros');
            sinErrores();
            if (document.querySelector('.o_za_chip.o_activa') || document.querySelector('.o_za_filtros_resumen')) { throw new Error('Al entrar no va ningún filtro prendido'); }
            if (document.querySelector('.o_za_otros_esperan')) { throw new Error('Nadie ajeno espera: no va el aviso'); }
            // Arriba ya no hay encabezado, cifras ni botón rojo (2026-12-20): el título queda para el lector de pantalla.
            if (!texto(document.querySelector('.o_za > h1.visually-hidden')).includes('Zona de Ataque')) { throw new Error('Falta el título'); }
            if (document.querySelector('.o_za_encabezado, .o_za_boton_rojo, .o_za_cifras')) { throw new Error('Arriba no va encabezado, cifras ni botón rojo'); }
            // Lo que más urge arriba: primero quien contestó, en su sección aparte; el globo de la hora dice cuándo contestó
            const primera = tarjetas()[0];
            if (!texto(primera).includes('Carla Contestó') || !primera.classList.contains('o_contesto')) { throw new Error('Quien contestó no va primero: ' + texto(primera)); }
            const hace = primera.querySelector('.o_za_hora_ultimo');
            if (!/^[0-9]{1,2}:[0-9]{2} [ap][.] m[.]$/.test(texto(hace)) && texto(hace) !== 'Ayer') { throw new Error('La hora del último mensaje: ' + texto(hace)); }
            if (!/^Contestó hace [34] min y espera respuesta$/.test(hace.title)) { throw new Error('El globo cuenta lo que dijo el cliente: ' + hace.title); }
            // La segunda línea: el último mensaje; como es del cliente y no se ha leído, en negrita y con su número
            const ultimo = primera.querySelector('.o_za_ultimo');
            if (texto(ultimo) !== 'Hola! Sí la vi, ¿todavía hay en gris?' || Number(getComputedStyle(ultimo).fontWeight) < 700) { throw new Error('Falta lo último del cliente: ' + texto(ultimo)); }
            if (texto(primera.querySelector('.o_za_sin_leer [aria-hidden]')) !== '1') { throw new Error('Falta el número de sin leer: ' + texto(primera)); }
            if (texto(primera.querySelector('.o_za_atiende_nombre')) !== 'Pamela Zona') { throw new Error('Quién atiende: ' + texto(primera)); }
            const secciones = [...document.querySelectorAll('.o_za_seccion_titulo')].map((e) => texto(e));
            if (!secciones[0].startsWith('Acaban de contestar') || !secciones[0].endsWith('1') || secciones.length !== 2) { throw new Error('Secciones: ' + secciones); }
            const cotizado = de('Diego Cotizado');
            if (!/[$][0-9]{3}[.][0-9]{2} cotizado/.test(texto(cotizado)) || !texto(cotizado).includes('Se puede escribir por el QR')) { throw new Error('La tarjeta no dice lo cotizado ni que se puede escribir: ' + texto(cotizado)); }
            if (!texto(cotizado).includes('+507')) { throw new Error('Falta el celular'); }
            if (!/En la Zona hace/.test(texto(cotizado))) { throw new Error('Falta cuánto lleva en la Zona'); }
            // La cuarta línea: la ventana en corto, con su punto (al cliente le escribieron por el oficial hace 30 h)
            const ventana = cotizado.querySelector('.o_za_linea_tres .o_za_ventana');
            if (!ventana || texto(ventana) !== 'Ventana cerrada' || !ventana.classList.contains('o_cerrada')) { throw new Error('La ventana en corto: ' + texto(ventana)); }
            if (cotizado.querySelector('.o_za_contacto')) { throw new Error('«QR» solo se dice cuando NO se puede'); }
            // El que pidió que no le escribamos dice por qué no se le puede escribir por el QR
            const no = de('Fabio No Escribir');
            if (!texto(no).includes('No por el QR') || !visible(no.querySelector('.o_za_contacto.o_no'))) { throw new Error('No dice por qué no se puede: ' + texto(no)); }
            // El segmentado: cinco con nombre corto en el orden del dueño (Míos, Esperan, Calientes, Ventana, Cotiz.)
            const fila = [...document.querySelectorAll('.o_za_chips .o_za_chip')].map((c) => c.dataset.filtro).join();
            if (fila !== 'mios,respondieron,calientes,ventana_abierta,cotizacion') { throw new Error('La fila de filtros: ' + fila); }
            const nombres = [...document.querySelectorAll('.o_za_chips .o_za_chip_nombre')].map(texto).join();
            if (nombres !== 'Míos,Esperan,Calientes,Ventana,Cotiz.') { throw new Error('Los nombres de la fila: ' + nombres); }
            if (document.querySelector('.o_za_tablero')) { throw new Error('Los números grandes ya van arriba, no en la lista'); }
            // Y dicen lo mismo que el servidor
            const cuenta = (f) => Number(texto(document.querySelector('.o_za_chip[data-filtro=' + f + '] .o_za_cuenta')));
            if (cuenta('respondieron') !== 1 || cuenta('mios') !== 4 || cuenta('calientes') < 1 || cuenta('cotizacion') !== 2) { throw new Error('Los números de la fila no cuadran'); }
            if (texto(document.querySelector('.o_za_chip_mas')) !== 'Más filtros') { throw new Error('El botón dice: ' + texto(document.querySelector('.o_za_chip_mas'))); }
            if (document.querySelector('.o_za_tarjeta_descartar') && texto(document.querySelector('.o_za_tarjeta_descartar'))) { throw new Error('La × de descartar no lleva texto'); }
            // Míos: solo los cuatro de Pamela; los números dicen cuántos quedarían si se prende otro además
            segmento('mios').click();
            await esperar(() => tarjetas().length === 4 && prendido('mios'), 'los cuatro de Pamela');
            await esperar(() => texto(document.querySelector('.o_za_filtros_total')) === '4 clientes' && document.querySelector('.o_za_filtros_resumen .o_za_quitar_filtros'), '«4 clientes · Quitar filtros»');
            if (cuenta('mios') !== 4 || cuenta('respondieron') !== 1 || cuenta('cotizacion') !== 2) { throw new Error('Los números no siguen a «Míos»'); }
            // Míos + Esperan: se combinan
            segmento('respondieron').click();
            await esperar(() => tarjetas().length === 1 && de('Carla Contestó') && prendido('mios') && prendido('respondieron'), 'Míos y Esperan a la vez');
            // Tocar el prendido lo apaga (como en Conversaciones): queda solo Esperan
            segmento('mios').click();
            await esperar(() => !prendido('mios') && prendido('respondieron') && tarjetas().length === 1, 'Míos apagado');
            // Apagar el último: todos otra vez
            segmento('respondieron').click();
            await esperar(() => tarjetas().length === 6 && !document.querySelector('.o_za_chip.o_activa'), 'sin filtros, todos');
            // «Más filtros ▾»: el resto (sin «Todos»: eso es «Quitar filtros»), con su nombre largo y su número
            await abrirMasFiltros();
            if (document.querySelector('.o_za_menu_filtros .o_za_chip[data-filtro=todos]')) { throw new Error('«Todos» ya no es un filtro'); }
            if (texto(document.querySelector('.o_za_menu_filtros .o_za_chip[data-filtro=libres] .o_za_chip_nombre')) !== 'Libres') { throw new Error('En el menú van los nombres largos'); }
            if (cuenta('libres') !== 1 || cuenta('apartados') !== 1 || cuenta('sin_seguimiento') !== 1) { throw new Error('Los conteos de los filtros no cuadran'); }
            (await filtro('libres')).click();
            await esperar(() => tarjetas().length === 1 && de('Hugo Libre'), 'el libre');
            await esperar(() => texto(document.querySelector('.o_za_chip_mas')) === 'Más filtros (1)', '«Más filtros (1)»');
            // Libres + Míos: nadie. La lista vacía ofrece quitar los filtros
            segmento('mios').click();
            await esperar(() => document.querySelector('.o_za_vacio'), 'la lista vacía');
            if (!texto(document.querySelector('.o_za_vacio')).includes('No hay clientes con esos filtros')) { throw new Error('Vacío: ' + texto(document.querySelector('.o_za_vacio'))); }
            document.querySelector('.o_za_vacio .o_za_quitar_filtros').click();
            await esperar(() => tarjetas().length === 6 && !document.querySelector('.o_za_chip.o_activa'), '«Quitar filtros» trae a todos');
            (await filtro('apartados')).click();
            await esperar(() => tarjetas().length === 1 && de('Hugo Libre'), 'el apartado');
            (await filtro('apartados')).click();
            (await filtro('sin_seguimiento')).click();
            await esperar(() => tarjetas().length === 1 && de('Elena Fría'), 'el sin seguimiento');
            document.querySelector('.o_za_filtros_resumen .o_za_quitar_filtros').click();
            await esperar(() => tarjetas().length === 6, 'todos otra vez');
            sinErrores();
            sinScrollDeLado('la cola');
        """
        self.navegador(codigo)

    def test_abre_sin_filtros_avisa_de_quien_espera_y_la_busqueda_no_cambia_la_cifra_de_arriba(self):
        """Se abre sin filtros (2026-12-22), tampoco el viejo guardado por navegador; con «Míos», si un cliente de otra persona
        espera respuesta, la lista lo dice y ofrece «Ver todos» (auditoría del 19 dic, E2). Y la cifra roja de arriba no
        baja al buscar (E4)."""
        carla = self.cliente('Carla Filtro', persona=self.persona2)
        self.la_zona_escribe(carla, usuario=self.persona2)
        self.el_cliente_contesta(carla, 'Sí, me interesa', minutos=5)
        self.cliente('Bruno Filtro', persona=self.persona)
        self.navegador("""
            localStorage.setItem('dcasa.za.filtro', JSON.stringify('libres'));
            await esperar(() => tarjetas().length === 2 && !document.querySelector('.o_za_chip.o_activa'), 'se abre sin filtros: los dos');
            if (document.querySelector('.o_za_otros_esperan')) { throw new Error('Sin filtros no falta nadie: sin aviso'); }
            document.querySelector('.o_za_chips .o_za_chip[data-filtro=mios]').click();
            await esperar(() => tarjetas().length === 1 && de('Bruno Filtro'), 'el de Pamela');
            if (localStorage.getItem('dcasa.za.filtro') !== null) { throw new Error('El filtro guardado por navegador se borra al abrir'); }
            // Cuántos esperan en TODA la Zona: el número del filtro «Esperan» y del título de la pestaña (la cifra de
            // arriba ya no existe: repetía al filtro; 2026-12-20). No baja al buscar ni al filtrar.
            const esperan = () => za().respondieron + ' esperan respuesta';
            if (esperan() !== '1 esperan respuesta') { throw new Error('Arriba: ' + esperan()); }
            await esperar(() => document.title.startsWith('(1) '), 'el número en el título de la pestaña');
            const aviso = await esperar(() => document.querySelector('.o_za_otros_esperan'), 'el aviso de quien espera fuera de «Míos»');
            if (!texto(aviso).includes('1 cliente que no es tuyo espera respuesta.')) { throw new Error('Aviso: ' + texto(aviso)); }
            aviso.querySelector('.o_za_ver_todos_aviso').click();
            await esperar(() => tarjetas().length === 2 && !document.querySelector('.o_za_otros_esperan') && !document.querySelector('.o_za_chip.o_activa'), '«Ver todos»');
            await escribir(document.querySelector('.o_za_buscador_campo'), 'Bruno');
            await esperar(() => tarjetas().length === 1 && de('Bruno Filtro'), 'lo buscado');
            if (esperan() !== '1 esperan respuesta') { throw new Error('La cifra de arriba cambió al buscar: ' + esperan()); }
            document.querySelector('.o_za_chips .o_za_chip[data-filtro=respondieron]').click();
            await esperar(() => document.querySelector('.o_za_vacio'), 'nadie con Esperan dentro de lo buscado');
            if (esperan() !== '1 esperan respuesta') { throw new Error('La cifra de arriba cambió con el filtro: ' + esperan()); }
            if (!texto(document.querySelector('.o_za_vacio')).includes('Quita los filtros o borra la búsqueda')) { throw new Error('Vacío: ' + texto(document.querySelector('.o_za_vacio'))); }
            sinErrores();
        """)

    def test_cada_filtro_del_segmentado_se_prende_y_se_apaga_como_en_conversaciones(self):
        """Los cinco (Míos, Esperan, Calientes, Ventana, Cotiz.): un toque filtra, otro toque lo quita y vuelve la lista
        completa; se combinan; «Quitar filtros» los quita todos. Se abre sin ninguno."""
        contesto = self.cliente('Ana Segmento', cotizar=True, persona=self.persona)
        self.la_zona_escribe(contesto)
        self.el_cliente_contesta(contesto, 'Sí, me interesa', minutos=2)
        self.cliente('Beto Segmento', temperatura=CRM.FRIO, horas=2, persona=self.persona2)   # ventana abierta
        self.cliente('Ciro Segmento', temperatura=CRM.TIBIO, cotizar=True, persona=self.persona2)
        self.cliente('Dora Segmento', temperatura=CRM.FRIO)
        self.navegador("""
            const segmento = (f) => document.querySelector('.o_za_chips .o_za_chip[data-filtro=' + f + ']');
            const prendido = (f) => segmento(f).getAttribute('aria-pressed') === 'true';
            const cuenta = (f) => Number(texto(segmento(f).querySelector('.o_za_cuenta')));
            await esperar(() => tarjetas().length === 4 && !document.querySelector('.o_za_chip.o_activa'), 'sin filtros, los cuatro');
            const esperado = { mios: 1, respondieron: 1, calientes: 1, ventana_abierta: 1, cotizacion: 2 };
            for (const [clave, n] of Object.entries(esperado)) {
                if (cuenta(clave) !== n) { throw new Error(clave + ' dice ' + cuenta(clave) + ' y no ' + n); }
                segmento(clave).click();
                await esperar(() => prendido(clave) && tarjetas().length === n && texto(document.querySelector('.o_za_filtros_total')) === n + (n === 1 ? ' cliente' : ' clientes'), clave + ' prendido');
                segmento(clave).click();
                await esperar(() => !prendido(clave) && tarjetas().length === 4 && !document.querySelector('.o_za_filtros_resumen'), clave + ' apagado: todos');
            }
            // Se combinan (Y) y «Quitar filtros» los quita todos
            segmento('cotizacion').click();
            await esperar(() => tarjetas().length === 2, 'Cotiz.');
            segmento('respondieron').click();
            await esperar(() => tarjetas().length === 1 && de('Ana Segmento') && prendido('cotizacion') && prendido('respondieron'), 'Cotiz. y Esperan');
            document.querySelector('.o_za_filtros_resumen .o_za_quitar_filtros').click();
            await esperar(() => tarjetas().length === 4 && !document.querySelector('.o_za_chip.o_activa'), '«Quitar filtros»: todos');
            sinErrores();
        """)

    def test_ver_mas_trae_el_resto_de_la_lista(self):
        for n in range(45):
            self.cliente(f'Cliente de lote {n:02d}', temperatura=CRM.FRIO, persona=self.persona, con_oficial=False,
                         motivo='sin_seguimiento')
        self.assertEqual(self.Caso.with_user(self.persona).za_cola()['total'], 45)
        codigo = """
            await esperar(() => tarjetas().length === 40, 'la primera tanda de 40');
            const mas = await esperar(() => document.querySelector('.o_za_ver_mas'), 'el botón «Ver más clientes»');
            if (!texto(document.querySelector('.o_za_total')).includes('Viendo 40 de 45')) { throw new Error('Cuenta: ' + texto(document.querySelector('.o_za_total'))); }
            mas.click();
            await esperar(() => tarjetas().length === 45, 'los 45');
            await esperar(() => !document.querySelector('.o_za_ver_mas'), 'que se quite «Ver más»');
            const nombres = tarjetas().map((t) => texto(t.querySelector('.o_za_cliente')));
            if (new Set(nombres).size !== 45) { throw new Error('Se repitieron clientes'); }
            sinErrores();
        """
        self.navegador(codigo)

    def test_estado_vacio_amable_y_quien_no_es_de_la_zona_no_la_ve(self):
        otra = self.cliente('Cliente de otra', persona=self.persona2)
        self.la_zona_escribe(otra, usuario=self.persona2)
        self.el_cliente_contesta(otra, 'Hola, ¿la tienen?', minutos=2)
        # Pamela no tiene nada suyo: con «Míos» la lista vacía NO dice «todo al día», dice que alguien espera y ofrece verlo.
        self.navegador("""
            (await filtro('mios')).click();
            await esperar(() => document.querySelector('.o_za_vacio'), 'el estado vacío');
            const vacio = texto(document.querySelector('.o_za_vacio'));
            if (!vacio.includes('No tienes clientes tuyos ahora') || vacio.includes('todo al día')) { throw new Error('Estado vacío: ' + vacio); }
            if (!texto(document.querySelector('.o_za_otros_esperan')).includes('1 cliente que no es tuyo espera respuesta.')) { throw new Error('Falta el aviso de quien espera'); }
            if (tarjetas().length) { throw new Error('No debía haber tarjetas'); }
            document.querySelector('.o_za_ver_todos').click();
            await esperar(() => tarjetas().length === 1, 'el cliente de Pilar con «Ver todos»');
            sinErrores();
        """)
        # Sin ningún cliente en la Zona: «Todo al día» desde que abre.
        self.Caso.sudo().search([]).write({'etapa': 'perdido'})
        self.navegador("""
            await esperar(() => document.querySelector('.o_za_vacio'), 'el estado vacío');
            if (document.querySelector('.o_za_otros_esperan')) { throw new Error('Nadie espera: sin aviso'); }
            await esperar(() => texto(document.querySelector('.o_za_vacio')).includes('Todo al día') && !document.querySelector('.o_za_ver_todos'), '«Todo al día» sin filtros');
        """)
        # La vendedora llega por la dirección: el servidor se lo niega y la pantalla lo dice claro.
        self.navegador("""
            await esperar(() => document.querySelector('.o_za_falla'), 'el aviso de que no es para ella');
            const aviso = texto(document.querySelector('.o_za_falla'));
            if (!aviso.includes('Esta pantalla no es para ti') || !aviso.includes('persona de la Zona')) { throw new Error('Aviso: ' + aviso); }
            if (tarjetas().length || document.querySelector('.o_za_boton_rojo')) { throw new Error('La vendedora no debería ver nada de la Zona'); }
        """, login=VENDEDORA)

    def test_mientras_llega_un_filtro_no_dice_que_no_hay_clientes(self):
        # Rojo del CI del 2026-12-31: sin nada en la lista y el filtro en camino, decía «No tienes clientes tuyos ahora».
        otra = self.cliente('Cliente de otra', persona=self.persona2)
        self.la_zona_escribe(otra, usuario=self.persona2)
        self.el_cliente_contesta(otra, 'Hola, ¿la tienen?', minutos=2)
        self.navegador("""
            await esperar(() => tarjetas().length === 1, 'la lista al abrir');
            const orm = za().orm;
            const real = orm.call;
            let soltar;
            const puerta = new Promise((ok) => { soltar = ok; });
            orm.call = async function (modelo, metodo, ...resto) {
                if (metodo === 'za_cola') { await puerta; }
                return real.call(this, modelo, metodo, ...resto);
            };
            za().casos = [];
            (await filtro('mios')).click();
            await esperar(() => document.querySelector('.o_za_esqueleto'), 'la forma de las tarjetas mientras llega');
            if (document.querySelector('.o_za_vacio')) { throw new Error('Dijo que no hay nadie antes de saberlo'); }
            soltar();
            await esperar(() => document.querySelector('.o_za_vacio') && !document.querySelector('.o_za_esqueleto'), 'el estado vacío');
            orm.call = real;
            if (!document.querySelector('.o_za_otros_esperan')) { throw new Error('Falta el aviso de quien espera'); }
            sinErrores();
        """)

    def test_un_filtro_tocado_mientras_abre_no_lo_pisa_la_primera_carga(self):
        # Rojo del CI del 2026-12-30: el filtro contestó ANTES que la primera lista, y esa (sin filtros) lo pisó 20 s.
        self.navegador("""
            const { ZaStore } = modulo('store');
            const lista = (id) => ({ casos: [{ id, cliente: { nombre: 'Cliente ' + id } }], total: 1, hay_mas: false, conteos: {}, usuario: {}, estado: {} });
            const pendientes = [];
            const llamar = (modelo, metodo, args, pedido) => metodo !== 'za_cola' ? Promise.resolve({})
                : new Promise((ok) => pendientes.push({ filtros: pedido.filtros.join(), ok }));
            const orm = { call: llamar, silent: { call: llamar } };
            const store = new ZaStore({ orm, notification: { add() {} } });
            const abre = store.iniciar();
            const filtra = store.alternarFiltro('mios');
            if (pendientes.map((p) => p.filtros).join('|') !== '|mios') { throw new Error('Se pidió: ' + JSON.stringify(pendientes)); }
            pendientes[1].ok(lista(2));
            await filtra;
            pendientes[0].ok(lista(1));
            await abre;
            if (store.casos.map((c) => c.id).join() !== '2' || store.cargando) { throw new Error('La primera carga pisó el filtro: ' + JSON.stringify(store.casos)); }
        """)


@tagged('post_install', '-at_install')
class TestElClienteEnElNavegador(PantallaCase):

    def test_abrir_enviar_y_el_doble_clic_no_manda_dos_veces(self):
        caso = self.cliente('Ana Doble Clic', cotizar=True, persona=self.persona)
        codigo = """
            await abrir('Ana Doble Clic');
            // La ficha: por qué cayó, lo cotizado y con qué nombre se escribe (la vendedora de origen)
            // La cabecera dice solo por dónde sale y de quién es el turno; lo demás vive en la ficha del 👤 (2026-12-20).
            const arriba = texto(document.querySelector('.o_za_ficha_cabeza .o_za_hechos'));
            if (!arriba.includes('Sale por el QR') || arriba.includes('Preguntó y no cerró') || arriba.includes('cotizado')) { throw new Error('La cabecera: ' + arriba); }
            document.querySelector('.o_za_ficha_datos').click();
            const ficha = await esperar(() => document.querySelector('.o_za_lado_ficha'), 'la ficha del cliente');
            const hechos = texto(ficha.querySelector('[data-vista=datos]'));
            if (!hechos.includes('Preguntó y no cerró') || !/[$][0-9]{3}[.][0-9]{2} cotizado/.test(hechos) || !hechos.includes('Escribes como Hillary')) { throw new Error('Los hechos: ' + hechos); }
            // Sus cotizaciones, con sus productos.
            const cotizaciones = ficha.querySelector('.o_za_vista[data-vista=cotizaciones]');
            await esperar(() => texto(cotizaciones).includes('Cotización S'), 'la cotización con sus líneas');
            if (!texto(cotizaciones).toUpperCase().includes('CAMA DE PRUEBA DE LA PANTALLA')) { throw new Error('Faltan las líneas: ' + texto(cotizaciones)); }
            document.querySelector('.o_za_ficha_cerrar').click();
            await esperar(() => !document.querySelector('.o_za_lado_ficha'), 'que se cierre la ficha');
            // Todavía no se le ha escrito: el chat lo dice y «Enviar» está apagado
            if (!texto(document.querySelector('.o_za_chat')).includes('Todavía no le has escrito')) { throw new Error('Falta el aviso del primer mensaje'); }
            const enviar = document.querySelector('.o_za_enviar');
            if (!enviar.disabled) { throw new Error('«Enviar» debería estar apagado sin texto'); }
            await escribir(document.querySelector('#o_za_texto'), "__TEXTO__");
            if (enviar.disabled) { throw new Error('«Enviar» debería prender con texto'); }
            // Doble clic: dos clics seguidos, uno solo sale
            enviar.click();
            enviar.click();
            await esperar(() => aqui('.o_za_chat .o_za_msg_nuestro', "__TEXTO__"), 'el mensaje en el chat');
            await esperar(() => texto(document.querySelector('.o_za_exito')).includes('Enviado'), 'el aviso «Enviado»');
            if (document.querySelector('#o_za_texto').value !== '') { throw new Error('La caja debía quedar vacía'); }
            if (document.querySelectorAll('.o_za_chat .o_za_msg_nuestro').length !== 1) { throw new Error('Salió más de uno'); }
            // El cliente de la fila ya lo tiene la persona (el turno)
            if (!texto(document.querySelector('.o_za_turno_texto')).includes('Lo tienes tú')) { throw new Error('El turno: ' + texto(document.querySelector('.o_za_turno_texto'))); }
            // Y las cifras de hoy subieron (están en «Resultados»)
            await esperar(() => za().esfuerzo.mensajes === 1, 'el mensaje contado hoy');
            sinErrores();
        """.replace('__TEXTO__', TEXTO)
        self.navegador(codigo)
        self.env.invalidate_all()
        mensajes = self.Mensaje.sudo().search([('conversacion_id', '=', caso.conversacion_id.id), ('tipo', '=', 'mensaje'),
                                               ('usuario_id', '=', self.persona.id)])
        self.assertEqual(len(mensajes), 1, 'el doble clic no manda dos veces')
        self.assertIn(TEXTO, mensajes.texto)
        self.assertEqual(len(self.envios_al_worker()), 1)
        self.assertEqual(self.env['dcasa.za.sesion'].sudo().search([('usuario_id', '=', self.persona.id)]).mensajes, 1)

    def test_la_hora_que_escoge_la_persona_no_la_cambia_un_servidor_lento(self):
        caso = self.cliente('Lena Lenta', persona=self.persona)
        self.la_zona_escribe(caso)
        self.el_cliente_contesta(caso, 'Escríbeme mañana', minutos=2)
        self.navegador("""
            await abrir('Lena Lenta');
            await escribir(document.querySelector('#o_za_texto'), 'Buenos días Lena.');
            // La sugerencia del servidor queda en el aire hasta que la prueba la suelta.
            const abrirX = XMLHttpRequest.prototype.open;
            const enviarX = XMLHttpRequest.prototype.send;
            const retenidas = [];
            XMLHttpRequest.prototype.open = function (metodo, url, ...resto) { this.urlPedida = String(url); return abrirX.call(this, metodo, url, ...resto); };
            XMLHttpRequest.prototype.send = function (cuerpo) {
                if (this.urlPedida.includes('za_estado')) { retenidas.push(() => enviarX.call(this, cuerpo)); } else { enviarX.call(this, cuerpo); }
            };
            document.querySelector('.o_za_programar_boton').click();
            await esperar(() => retenidas.length, 'que le pregunte la hora al servidor');
            (await esperar(() => document.querySelector('.o_za_manana_8'), 'el atajo')).click();
            const campo = await esperar(() => document.querySelector('#o_za_cuando')?.value && document.querySelector('#o_za_cuando'), 'la hora escogida');
            await escribir(campo, campo.value.slice(0, 11) + '09:17');
            const escogida = campo.value;
            XMLHttpRequest.prototype.send = enviarX;
            const antes = za().estado;
            retenidas.forEach((soltar) => soltar());
            await esperar(() => za().estado !== antes, 'la respuesta tardía');
            await pausa(100);
            if (campo.value !== escogida) { throw new Error('La cambió el servidor: ' + escogida + ' → ' + campo.value); }
            sinErrores();
        """)

    def test_programar_con_la_apertura_del_horario_por_omision_y_ver_lo_programado(self):
        self.ajustes.write({'horario_inicio': 8.0, 'horario_fin': 17.0})
        caso = self.cliente('Bea Programada', persona=self.persona)
        self.la_zona_escribe(caso)
        self.el_cliente_contesta(caso, 'Escríbeme mañana, por favor', minutos=2)
        codigo = """
            await abrir('Bea Programada');
            await escribir(document.querySelector('#o_za_texto'), 'Buenos días Bea, te escribo por la cama que viste.');
            document.querySelector('.o_za_programar_boton').click();
            const campo = await esperar(() => document.querySelector('#o_za_cuando'), 'el selector de fecha y hora');
            // Por omisión, la apertura del horario que sugiere el servidor, en hora de Panamá
            const sugerido = za().estado.programar_sugerido;
            if (!sugerido) { throw new Error('El servidor no sugirió una hora'); }
            await esperar(() => campo.value, 'la hora por omisión');
            const esperado = modulo('formato').aCampoDeFecha(sugerido);
            if (campo.value !== esperado || !campo.value.endsWith('T08:00')) { throw new Error('Por omisión debía ser la apertura (08:00): ' + campo.value + ' / ' + esperado); }
            if (!campo.min || !campo.max) { throw new Error('Faltan los límites del selector (1 minuto a 30 días)'); }
            if (!texto(document.querySelector('.o_za_programar')).includes('Horario laboral')) { throw new Error('Falta decir el horario'); }
            // «Apertura» devuelve la hora de apertura después de cambiarla
            await escribir(campo, '2027-01-02T15:30');
            document.querySelector('.o_za_apertura').click();
            await esperar(() => campo.value === esperado, 'que «Apertura» vuelva a la hora de apertura');
            document.querySelector('.o_za_confirmar_programar').click();
            await esperar(() => texto(document.querySelector('.o_za_exito')).includes('Programado para'), 'el aviso «Programado para»');
            const programado = await esperar(() => aqui('.o_za_chat .o_za_msg', 'Buenos días Bea'), 'el programado en el chat');
            if (!texto(programado).includes('Sale ')) { throw new Error('El programado no dice cuándo sale: ' + texto(programado)); }
            if (!texto(document.querySelector('.o_za_programados_titulo')).includes('Programados')) { throw new Error('Falta la sección «Programados»'); }
            if (document.querySelector('#o_za_texto').value !== '') { throw new Error('La caja debía quedar vacía'); }
            sinErrores();
        """
        self.navegador(codigo)
        self.env.invalidate_all()
        programado = self.Mensaje.sudo().search([('conversacion_id', '=', caso.conversacion_id.id),
                                                 ('estado_envio', '=', 'programado')])
        self.assertEqual(len(programado), 1)
        self.assertEqual(programado.programado_para, proxima_apertura(self.ajustes.horario(), fields.Datetime.now()),
                         'sale a la hora de apertura que sugirió el servidor')

    def test_un_error_del_servidor_se_muestra_tal_cual_y_el_texto_no_se_pierde(self):
        caso = self.cliente('Cora Con Turno Ajeno', persona=self.persona)
        # Pilar lo está atendiendo (su turno no ha vencido): el servidor no deja escribir a Pamela.
        caso.sudo().write({'reclamado_por': self.persona2.id,
                           'reclamado_hasta': fields.Datetime.now() + timedelta(minutes=30), 'atiende': 'persona'})
        codigo = """
            await abrir('Cora Con Turno Ajeno');
            const turno = texto(document.querySelector('.o_za_turno_texto'));
            if (!turno.includes('Lo atiende Pilar Zona')) { throw new Error('El turno: ' + turno); }
            if (document.querySelector('.o_za_tomar')) { throw new Error('No debería ofrecer «Tomar» si lo atiende otra persona'); }
            await escribir(document.querySelector('#o_za_texto'), 'Hola Cora, ¿pudiste ver la cotización?');
            document.querySelector('.o_za_enviar').click();
            const error = await esperar(() => document.querySelector('.o_za_caja .o_za_error'), 'el error del servidor');
            if (!texto(error).includes('Lo atiende Pilar Zona')) { throw new Error('El error no es el del servidor: ' + texto(error)); }
            if (!texto(error).includes('no se perdió')) { throw new Error('No dice que el texto sigue'); }
            // El texto sigue en la caja, el botón vuelve a servir y la persona puede reintentar
            const caja = document.querySelector('#o_za_texto');
            if (caja.value !== 'Hola Cora, ¿pudiste ver la cotización?') { throw new Error('Se perdió el texto: ' + caja.value); }
            if (document.querySelector('.o_za_enviar').disabled) { throw new Error('«Enviar» debía volver a estar disponible'); }
            if (document.querySelector('.o_za_chat .o_za_msg_nuestro')) { throw new Error('No debía salir nada'); }
            // Aunque cierre el cliente y lo vuelva a abrir, el texto sigue ahí (se guardó aparte)
            document.querySelector('.o_za_cerrar').click();
            await esperar(() => !document.querySelector('.o_za_detalle'), 'que se cierre el cliente');
            await abrir('Cora Con Turno Ajeno');
            if (document.querySelector('#o_za_texto').value !== 'Hola Cora, ¿pudiste ver la cotización?') { throw new Error('El texto no volvió: ' + document.querySelector('#o_za_texto').value); }
            sinErrores();
        """
        self.navegador(codigo)
        self.env.invalidate_all()
        self.assertFalse(self.Mensaje.sudo().search([('conversacion_id', '=', caso.conversacion_id.id)]),
                         'con el error no salió nada')

    def test_tomar_devolver_al_asistente_y_descartar(self):
        libre = self.cliente('Dora Libre', persona=self.persona)
        self.la_zona_escribe(libre)
        self.soltar(libre)
        self.cliente('Eli Descartada', temperatura=CRM.FRIO, persona=self.persona)
        codigo = """
            await abrir('Dora Libre');
            if (!texto(document.querySelector('.o_za_turno_texto')).includes('Nadie lo ha tomado')) { throw new Error('El turno: ' + texto(document.querySelector('.o_za_turno_texto'))); }
            document.querySelector('.o_za_tomar').click();
            await esperar(() => texto(document.querySelector('.o_za_turno_texto')).includes('Lo tienes tú hasta'), 'que sea suyo');
            if (document.querySelector('.o_za_tomar')) { throw new Error('«Tomar» debía irse'); }
            if (!texto(de('Dora Libre')).includes('Lo tienes tú')) { throw new Error('La tarjeta no dice que es suyo'); }
            // Devolver al asistente, con una nota
            document.querySelector('.o_za_devolver').click();
            const nota = await esperar(() => document.querySelector('#o_za_nota'), 'la nota para el asistente');
            await escribir(nota, 'Me dijo que pasa el viernes por la tienda');
            document.querySelector('.o_za_confirmar_devolver').click();
            await esperar(() => texto(document.querySelector('.o_za_turno_texto')).includes('el asistente (Juan)'), 'que vuelva a Juan');
            if (document.querySelector('#o_za_nota')) { throw new Error('La nota debía cerrarse'); }
            if (!document.querySelector('.o_za_tomar')) { throw new Error('«Tomar» debía volver'); }
            // Descartar de un toque, con motivos rápidos
            document.querySelector('.o_za_cerrar').click();
            await abrir('Eli Descartada');
            document.querySelector('.o_za_descartar').click();
            await esperar(() => document.querySelectorAll('.o_za_motivo').length === 5, 'los cinco motivos');
            const motivos = [...document.querySelectorAll('.o_za_motivo')].map((m) => m.getAttribute('data-motivo'));
            if (motivos.join() !== 'no_le_interesa,compro_en_otro_lado,numero_equivocado,duplicado,otro') { throw new Error('Motivos: ' + motivos); }
            document.querySelector('.o_za_motivo[data-motivo=compro_en_otro_lado]').click();
            await esperar(() => !de('Eli Descartada'), 'que se vaya de la lista');
            await esperar(() => !document.querySelector('.o_za_detalle'), 'que se cierre el cliente');
            await esperar(() => aqui('.o_notification', 'Descartado'), 'el aviso «Descartado»');
            sinErrores();
        """
        self.navegador(codigo)
        self.env.invalidate_all()
        self.assertEqual((libre.atiende, bool(libre.reclamado_por)), ('juan', False))
        devolver = self.env['dcasa.za.evento'].sudo().search([('caso_id', '=', libre.id), ('tipo', '=', 'devolver')])
        self.assertEqual((devolver.datos or {}).get('nota'), 'Me dijo que pasa el viernes por la tienda')
        descartada = self.Caso.sudo().search([('partner_id.name', '=', 'Eli Descartada')])
        self.assertEqual((descartada.etapa, descartada.motivo_perdida), ('perdido', 'compro_en_otro_lado'))

    def test_lo_del_oficial_se_ve_abierto_en_gris_cuando_se_escribe_por_el_qr(self):
        caso = self.cliente('Flor Con Oficial', persona=self.persona)
        self.la_zona_escribe(caso)
        self.el_cliente_contesta(caso, 'Hola Hillary, aquí sigo', minutos=1)
        codigo = """
            await abrir('Flor Con Oficial');
            const oficial = await esperar(() => document.querySelector('section.o_za_oficial'), 'lo del WhatsApp oficial');
            // Siempre abierto (ya no es un <details>), en gris, con la nota de que por ahí ya no se escribe
            if (document.querySelector('details.o_za_oficial') || !oficial.classList.contains('o_gris')) { throw new Error('Lo del oficial debe verse abierto y en gris'); }
            const rotulo = oficial.querySelector('.o_za_oficial_rotulo');
            if (!texto(rotulo).includes('Antes, por el WhatsApp oficial') || !rotulo.title.includes('por el oficial ya no se puede escribir (ventana cerrada): sigue por el QR')) { throw new Error('La nota: ' + texto(rotulo) + ' / ' + rotulo.title); }
            await esperar(() => oficial.querySelectorAll('.o_za_msg.o_contexto').length === 3, 'los tres mensajes del oficial');
            // Va arriba del chat del QR, no dentro de él, y se ve distinto (gris, sin lados)
            const chat = document.querySelector('.o_za_chat');
            if (!(oficial.compareDocumentPosition(chat) & Node.DOCUMENT_POSITION_FOLLOWING)) { throw new Error('El oficial va arriba del QR'); }
            if (document.querySelector('.o_za_chat .o_contexto')) { throw new Error('El oficial no es parte del chat del QR'); }
            const contexto = getComputedStyle(oficial.querySelector('.o_contexto'));
            const nuestro = getComputedStyle(document.querySelector('.o_za_chat .o_za_msg_nuestro'));
            if (contexto.backgroundColor === nuestro.backgroundColor) { throw new Error('El oficial se ve igual que lo nuestro'); }
            if (contraste(oficial.querySelector('.o_contexto .o_za_msg_texto')) < 4.5) { throw new Error('El oficial en gris se lee mal'); }
            // El rótulo NO pliega el chat (pedido del dueño, 2026-12-20: «el chat siempre debería estar abierto»)
            rotulo.click();
            await pausa(200);
            if (![...oficial.querySelectorAll('.o_za_msg')].every(visible)) { throw new Error('Tocar el rótulo no debe esconder los mensajes'); }
            // Sale por el QR (lo dice la cabecera; sobre la caja queda para el lector de pantalla); «Programar» sigue
            if (texto(document.querySelector('.o_za_ficha_cabeza .o_za_canal')) !== 'Sale por el QR') { throw new Error('La cabecera: ' + texto(document.querySelector('.o_za_ficha_cabeza .o_za_canal'))); }
            if (texto(document.querySelector('.o_za_sale_por')) !== 'Sale por el QR') { throw new Error('El rótulo de la caja: ' + texto(document.querySelector('.o_za_sale_por'))); }
            if (document.querySelector('.o_za_programar_boton').disabled) { throw new Error('Por el QR se puede programar'); }
            if (!document.querySelector('.o_za_chat .o_za_msg_cliente') || !document.querySelector('.o_za_chat .o_za_msg_nuestro')) { throw new Error('Falta algo del chat del QR'); }
            if (document.querySelectorAll('#o_za_texto').length !== 1) { throw new Error('Una sola caja de escribir'); }
            sinErrores();
        """
        self.navegador(codigo)

    def test_con_la_ventana_abierta_el_oficial_es_el_chat_donde_se_escribe(self):
        caso = self.cliente('Olga Ventana Abierta', persona=self.persona)
        caso.sudo().pasado_en = fields.Datetime.now() - timedelta(minutes=30)   # el pase fue antes de que volviera
        oficial = caso.sudo().conversacion_oficial_id
        ts = fields.Datetime.now() - timedelta(minutes=2)
        self.Conversacion._registrar_mensaje(self.datos('Hola, ¿siguen teniendo la cama?', 'whatsapp_cloud',
                                                        oficial.id_externo, 'cliente', ts))
        oficial.write({'ultimo_mensaje_cliente': ts, 'ultimo_mensaje_autor': 'cliente', 'ultima_actividad': ts})
        self.assertEqual(self.Caso.with_user(self.persona).za_tarjeta(caso.id)['escribe_por'], 'oficial')
        codigo = """
            await abrir('Olga Ventana Abierta');
            const oficial = await esperar(() => document.querySelector('section.o_za_oficial.o_activo'), 'el oficial como chat de trabajo');
            // La ventana se dice UNA vez, en la cabecera: «Sale por el oficial · Ventana abierta · cierra…»
            const rotulo = texto(document.querySelector('.o_za_ficha_cabeza .o_za_hechos'));
            if (!rotulo.includes('Sale por el oficial') || !/Ventana abierta · cierra .*[0-9]{1,2}:[0-9]{2}/.test(rotulo)) { throw new Error('La cabecera: ' + rotulo); }
            if (!visible(document.querySelector('.o_za_ficha_cabeza .o_za_ventana_ficha'))) { throw new Error('Con el oficial, la ventana se ve en la cabecera'); }
            // Sus mensajes con sus colores (no en gris) y el más nuevo abajo
            if (oficial.querySelector('.o_contexto')) { throw new Error('Con la ventana abierta no va en gris'); }
            const burbujas = [...oficial.querySelectorAll('.o_za_msg')];
            if (!texto(burbujas[burbujas.length - 1]).includes('siguen teniendo la cama')) { throw new Error('Lo último del cliente debe ir abajo'); }
            // Va abajo, después del chat del QR, junto a la caja; sin «Todavía no le has escrito por el QR»
            const chat = document.querySelector('.o_za_chat');
            if (!(chat.compareDocumentPosition(oficial) & Node.DOCUMENT_POSITION_FOLLOWING)) { throw new Error('El oficial va abajo, junto a la caja'); }
            if (document.querySelector('.o_za_chat_vacio')) { throw new Error('No se dice «Todavía no le has escrito por el QR»'); }
            if (texto(document.querySelector('.o_za_sale_por')) !== 'Sale por el WhatsApp oficial') { throw new Error('El rótulo de la caja: ' + texto(document.querySelector('.o_za_sale_por'))); }
            if (!document.querySelector('.o_za_programar_boton').disabled) { throw new Error('Por el oficial no se programa'); }
            // Enviar: sale por el oficial y aparece ahí
            await escribir(document.querySelector('#o_za_texto'), "__TEXTO__");
            document.querySelector('.o_za_enviar').click();
            await esperar(() => aqui('.o_za_oficial .o_za_msg_nuestro', "__TEXTO__"), 'lo enviado en el chat oficial');
            if (document.querySelector('.o_za_chat .o_za_msg_nuestro')) { throw new Error('No salió por el QR'); }
            sinErrores();
        """.replace('__TEXTO__', TEXTO)
        self.navegador(codigo)
        self.env.invalidate_all()
        enviado = self.Mensaje.sudo().search([('conversacion_id', '=', oficial.id), ('usuario_id', '=', self.persona.id),
                                              ('tipo', '=', 'mensaje')])
        self.assertEqual(len(enviado), 1)
        self.assertEqual(self.envios_al_worker()[-1]['canal'], 'whatsapp_cloud')


@tagged('post_install', '-at_install')
class TestElBotonRojoEnElNavegador(PantallaCase):

    def test_la_persona_pausa_y_solo_gerencia_reanuda(self):
        caso = self.cliente('Gabi Pausada', persona=self.persona)
        self.la_zona_escribe(caso)
        # 1) La persona toca el botón rojo: el aviso de arriba, sin botón para reanudar, y la caja apagada.
        self.navegador("""
            await abrir('Gabi Pausada');
            await escribir(document.querySelector('#o_za_texto'), 'Hola Gabi');
            // «Pausar la Zona» ya no está en la pantalla (vive en Ajustes de la Zona, 2026-12-20): se pausa por el servidor.
            if (document.querySelector('.o_za_boton_rojo') || aqui('button', 'Pausar')) { throw new Error('El botón rojo ya no va en la pantalla'); }
            await za().pausar();
            const aviso = await esperar(() => document.querySelector('.o_za_pausa'), 'el aviso de que está en pausa');
            if (!texto(aviso).includes('La Zona está en pausa') || !texto(aviso).includes('La reanuda Gerencia')) { throw new Error('Aviso: ' + texto(aviso)); }
            if (!texto(aviso).includes('Pamela Zona')) { throw new Error('No dice quién la pausó'); }
            if (aqui('button', 'Reanudar')) { throw new Error('La persona no puede reanudar: no debe ver el botón'); }
            const caja = document.querySelector('#o_za_texto');
            await esperar(() => caja.disabled, 'la caja apagada');
            if (!document.querySelector('.o_za_enviar').disabled || !document.querySelector('.o_za_programar_boton').disabled) { throw new Error('Enviar y Programar deben apagarse'); }
            if (!texto(document.querySelector('.o_za_bloqueo')).includes('en pausa')) { throw new Error('La caja no dice por qué'); }
            if (caja.value !== 'Hola Gabi') { throw new Error('Se perdió el texto'); }
            sinErrores();
        """)
        self.env.invalidate_all()
        self.assertTrue(self.env['dcasa.za.ajustes'].obtener().pausada)
        # 2) Gerencia sí la ve y la reanuda.
        self.navegador("""
            const aviso = await esperar(() => document.querySelector('.o_za_pausa'), 'el aviso de pausa para Gerencia');
            if (texto(aviso).includes('La reanuda Gerencia')) { throw new Error('A Gerencia no se le dice que la reanuda Gerencia'); }
            const reanudar = await esperar(() => aviso.querySelector('.o_za_boton_reanudar'), 'el botón de reanudar');
            reanudar.click();
            await esperar(() => !document.querySelector('.o_za_pausa'), 'que se quite el aviso');
            if (aqui('button', 'Reanudar')) { throw new Error('Ya no debía haber botón de reanudar'); }
            sinErrores();
        """, login=GERENTE)
        self.env.invalidate_all()
        self.assertFalse(self.env['dcasa.za.ajustes'].obtener().pausada)
        # 3) Y la persona vuelve a poder escribir.
        self.navegador("""
            await abrir('Gabi Pausada');
            const caja = document.querySelector('#o_za_texto');
            if (caja.disabled) { throw new Error('La caja debía estar disponible otra vez'); }
            if (document.querySelector('.o_za_bloqueo')) { throw new Error('Ya no debía haber bloqueo'); }
        """)

    def test_con_la_zona_pausada_desde_antes_la_pantalla_abre_con_el_aviso(self):
        self.env['dcasa.za.ajustes'].obtener()._pausar(self.gerente, canal='pantalla')
        self.cliente('Hana Ya Pausada', persona=self.persona)
        self.navegador("""
            await esperar(() => document.querySelector('.o_za_pausa'), 'el aviso desde que abre');
            if (!texto(document.querySelector('.o_za_pausa')).includes('Gema Gerente')) { throw new Error('No dice quién la pausó'); }
            await abrir('Hana Ya Pausada');
            await esperar(() => document.querySelector('#o_za_texto').disabled, 'la caja apagada');
        """)


@tagged('post_install', '-at_install')
class TestElRelojEnElNavegador(PantallaCase):

    def test_el_latido_las_cifras_el_titulo_y_el_aviso_sonoro(self):
        contesto = self.cliente('Iris Contestó', cotizar=True, persona=self.persona)
        self.la_zona_escribe(contesto)
        self.el_cliente_contesta(contesto, 'Hola, ya la vi', minutos=1)
        otro = self.cliente('Joel Sin Respuesta', persona=self.persona)
        self.la_zona_escribe(otro, 'Buenos días, soy Hillary de D\'CASA. ¿Seguimos con la cama?')
        codigo = """
            await esperar(() => tarjetas().length === 2, 'las dos de Pamela');
            // Las cifras de hoy salen de la API: dos mensajes enviados (se ven en «Resultados»)
            await esperar(() => za().esfuerzo.mensajes === 2, 'los mensajes de hoy');
            // Arriba ya no hay cifras (2026-12-20): Iris espera respuesta y lo dice el filtro «Esperan», en rojo.
            const esperan = await esperar(() => document.querySelector('.o_za_chips .o_za_chip[data-filtro=respondieron]'), 'el filtro de quienes esperan');
            if (texto(esperan.querySelector('.o_za_cuenta')) !== '1' || !esperan.classList.contains('o_con_urgencia')) { throw new Error('Esperan: ' + texto(esperan)); }
            if (document.querySelector('.o_za_encabezado, .o_za_cifras')) { throw new Error('Las cifras ya no van arriba'); }
            // El número de quien contestó va en el título de la pestaña
            await esperar(() => document.title.startsWith('(1) '), 'el número en el título');
            const llamadas = [];
            const original = za().orm.call;
            za().orm.call = function (modelo, metodo, ...resto) { llamadas.push(metodo); return original.call(this, modelo, metodo, ...resto); };
            const cuantas = (metodo) => llamadas.filter((m) => m === metodo).length;
            // El reloj: con la pestaña a la vista pide la cola y da el latido; escondida, no.
            const { RITMO } = modulo('store');
            RITMO.cola = 250;
            RITMO.latido = 250;
            za().iniciarReloj();
            await esperar(() => cuantas('za_cola') >= 2 && cuantas('za_latido') >= 2, 'el reloj con la pestaña a la vista');
            Object.defineProperty(document, 'visibilityState', { configurable: true, get: () => 'hidden' });
            await pausa(500);
            llamadas.length = 0;
            await pausa(1200);
            if (cuantas('za_cola') || cuantas('za_latido')) { throw new Error('Con la pestaña escondida no debe pedir nada: ' + llamadas); }
            Object.defineProperty(document, 'visibilityState', { configurable: true, get: () => 'visible' });
            await esperar(() => cuantas('za_cola') >= 1 && cuantas('za_latido') >= 1, 'que vuelva al ver la pestaña');
            za().detenerReloj();
            // Quien contesta sube al tope y avisa: una vez, con sonido solo si está encendido y la persona ya tocó la pantalla.
            let tonos = 0;
            window.AudioContext = class {
                constructor() { this.state = 'running'; this.currentTime = 0; this.destination = {}; }
                resume() {}
                createOscillator() { tonos++; return { type: '', frequency: { value: 0 }, connect: (x) => x, start() {}, stop() {} }; }
                createGain() { return { gain: { setValueAtTime() {}, exponentialRampToValueAtTime() {} }, connect: (x) => x }; }
            };
            const idDeIris = za().casos.find((c) => c.cliente.nombre === 'Iris Contestó').id;
            // Se vuelve el reloj atrás: como si Iris todavía no hubiera contestado en la última revisión
            const simular = async () => {
                await esperar(() => !za().refrescando, 'que termine la revisión anterior');
                za().casos = za().casos.map((c) => (c.id === idDeIris ? { ...c, espera_respuesta: false } : c));
                za().conteos = { ...za().conteos, respondieron: 0 };
                za().nuevos = {};
                await za().refrescar();
            };
            za().interaccion = false;
            za().sonido = true;
            await simular();
            if (tonos) { throw new Error('No debe sonar antes de que la persona toque la pantalla'); }
            za().interaccion = true;
            za().sonido = false;
            await simular();
            if (tonos) { throw new Error('No debe sonar con el sonido apagado'); }
            za().sonido = true;
            await simular();
            if (tonos !== 2) { throw new Error('Debía sonar el aviso (dos tonos), sonaron ' + tonos); }
            await esperar(() => aqui('.o_notification', 'Iris Contestó contestó'), 'la notificación de quien contestó');
            await esperar(() => de('Iris Contestó') && de('Iris Contestó').querySelector('.o_za_nuevo') && tarjetas()[0] === de('Iris Contestó'), 'Iris al tope con su marca «Nuevo»');
            if (!document.title.startsWith('(1) ')) { throw new Error('El título: ' + document.title); }
            // Al abrirla se le quita la marca de nuevo
            await abrir('Iris Contestó');
            if (de('Iris Contestó').querySelector('.o_za_nuevo')) { throw new Error('Al abrirla debía quitarse «Nuevo»'); }
            // Apagar el sonido se recuerda y se dice en el botón
            document.querySelector('.o_za_sonido').click();
            await esperar(() => document.querySelector('.o_za_sonido').getAttribute('aria-pressed') === 'false', 'el sonido apagado');
            if (!document.querySelector('.o_za_sonido').getAttribute('aria-label').includes('apagado')) { throw new Error('El botón no dice que está apagado'); }
            if (JSON.parse(localStorage.getItem('dcasa.za.sonido')) !== false) { throw new Error('No recordó el sonido apagado'); }
            localStorage.removeItem('dcasa.za.sonido');
            sinErrores();
        """
        self.navegador(codigo)
        self.env.invalidate_all()
        sesion = self.env['dcasa.za.sesion'].sudo().search([('usuario_id', '=', self.persona.id)])
        self.assertTrue(sesion.ultimo_latido, 'la pantalla dio su latido')
        self.assertEqual(sesion.mensajes, 2)

    def test_si_la_cola_no_se_puede_actualizar_lo_dice_y_no_se_cae(self):
        self.cliente('Kiko Sin Red', persona=self.persona)
        self.navegador("""
            await esperar(() => tarjetas().length === 1, 'la tarjeta');
            za().orm.call = () => Promise.reject(new Error('sin red'));
            await za().refrescar();
            await esperar(() => document.querySelector('.o_za_sin_conexion'), 'el aviso de que no se pudo actualizar');
            if (!texto(document.querySelector('.o_za_sin_conexion')).includes('No se pudo actualizar')) { throw new Error('Aviso: ' + texto(document.querySelector('.o_za_sin_conexion'))); }
            if (tarjetas().length !== 1) { throw new Error('Se debía quedar lo que había'); }
        """)


@tagged('post_install', '-at_install')
class TestLasFuncionesEnchufadasEnElNavegador(PantallaCase):

    def test_solo_aparece_lo_que_el_servidor_trae_y_las_funciones_nuevas_se_enchufan(self):
        self.cliente('Lola Con Funciones', cotizar=True, persona=self.persona)
        # «Lote» solo sale con el envío masivo encendido (apagado de fábrica, decisión del dueño 2026-12-18)
        self.env['ir.config_parameter'].sudo().set_param('dcasa_zona_ataque.envio_masivo_encendido', '1')
        codigo = """
            await esperar(() => tarjetas().length === 1, 'la tarjeta');
            const { Component, xml } = odoo.loader.modules.get('@odoo/owl');
            const { registry } = odoo.loader.modules.get('@web/core/registry');
            const categoria = registry.category('dcasa_za_funciones');
            // Con lo que trae el servidor se ven las seis funciones de verdad (cada una con su componente registrado)
            // («Nuevo cliente» y «Ráfaga» salieron de la pantalla el 2026-12-20: ``oculta`` en ``funciones.js``)
            const reales = ['cerrar_venta', 'lote', 'resultados', 'tres_versiones'];
            // (``mandar_chofer`` la enchufa dcasa_choferes cuando está instalado: no es una de las seis de la Zona)
            const ids = () => za().funciones.map((f) => f.id).filter((id) => id !== 'mandar_chofer' && id !== 'mis_pedidos').sort().join();
            if (ids() !== reales.join()) { throw new Error('Funciones visibles: ' + ids()); }
            await esperar(() => document.querySelector('.o_za_barra'), 'la barra de funciones');
            // Si el servidor no trajera NINGÚN método, no hay barra ni botones (y nada se rompe)
            const original = za().estado.funciones;
            za().estado = { ...za().estado, funciones: [] };
            await esperar(() => !document.querySelector('.o_za_barra') && !document.querySelector('.o_za_nav_inferior [data-nav=lote]'), 'que se vaya la barra');
            // Si le faltara un solo método de una función, esa función no se ve y las demás sí
            za().estado = { ...za().estado, funciones: original.filter((m) => m !== 'za_lote_quitar') };
            await esperar(() => document.querySelector('.o_za_pestana[data-funcion=resultados]') && !document.querySelector('.o_za_atajo[data-funcion=lote]'), 'que falte solo el lote');
            za().estado = { ...za().estado, funciones: original };
            await atajo('lote');
            // Una nueva del todo (barra y caja), con un método que sí existe, y una con un método que NO existe
            const hecha = (clase, texto) => class extends Component { static template = xml({ raw: ['<div class="' + clase + '">' + texto + '</div>'] }); static props = ['*']; };
            categoria.add('prueba_barra', { Componente: hecha('prueba_panel', 'Panel de prueba'), etiqueta: 'Prueba de barra', lugar: 'barra', metodos: ['za_estado'] });
            categoria.add('prueba_caja', { Componente: hecha('prueba_caja', 'Caja de prueba'), etiqueta: 'Prueba de caja', lugar: 'caja', metodos: ['za_estado'] });
            categoria.add('prueba_falta', { Componente: hecha('prueba_falta', 'No debe verse'), etiqueta: 'Prueba que falta', lugar: 'barra', metodos: ['za_no_existe_todavia'] });
            za().estado = { ...za().estado };   // que la pantalla vuelva a mirar qué funciones hay
            await esperar(() => document.querySelector('.o_za_atajo[data-funcion=prueba_barra]'), 'el botón de la función nueva');
            if (document.querySelector('[data-funcion=prueba_falta]')) { throw new Error('Una función con un método que el servidor no trae no se ve'); }
            // La de la barra abre un panel y se cierra
            document.querySelector('.o_za_atajo[data-funcion=prueba_barra]').click();
            await esperar(() => document.querySelector('.o_za_panel_funcion .prueba_panel'), 'el panel de la función');
            if (!texto(document.querySelector('.o_za_panel_cabeza')).includes('Prueba de barra')) { throw new Error('El panel no dice qué es'); }
            document.querySelector('.o_za_panel_cabeza button').click();
            await esperar(() => !document.querySelector('.o_za_panel_funcion'), 'que se cierre el panel');
            // Las pestañas cambian el cuerpo y «Clientes» lo devuelve
            document.querySelector('.o_za_pestana[data-funcion=resultados]').click();
            await esperar(() => document.querySelector('.o_za_mis_resultados') && !tarjetas().length, 'la pestaña de resultados');
            aqui('.o_za_pestana', 'Clientes').click();
            await esperar(() => tarjetas().length === 1, 'que vuelvan los clientes');
            // En el caso (Cerrar venta, al lado del cliente) y en la caja (la nueva, sobre la caja de escribir)
            await abrir('Lola Con Funciones');
            await esperar(() => document.querySelector('.o_za_funcion_caja_boton[data-funcion=prueba_caja]'), 'el botón de la caja');
            document.querySelector('.o_za_funcion_caja_boton[data-funcion=prueba_caja]').click();
            await esperar(() => document.querySelector('.o_za_funcion_caja .prueba_caja'), 'la función de la caja abierta');
            document.querySelector('.o_za_funcion_caso[data-funcion=cerrar_venta]').click();
            await esperar(() => document.querySelector('.o_za_lado .o_za_cv'), 'Cerrar venta al lado del cliente');
            sinErrores();
            ['prueba_barra', 'prueba_caja', 'prueba_falta'].forEach((id) => categoria.remove(id));
        """
        self.navegador(codigo)

    def test_la_deteccion_en_funciones_js_es_pura_y_exacta(self):
        self.cliente('Mari Detecta', persona=self.persona)
        codigo = """
            await esperar(() => tarjetas().length === 1, 'la tarjeta');
            const { funcionesVisibles, FUNCIONES_CONOCIDAS } = modulo('funciones');
            const falso = (registradas) => ({ getEntries: () => registradas });
            const C = class {};
            // Sin componente, nada se ve aunque el servidor tenga el método
            if (funcionesVisibles(['za_mis_resultados'], falso([])).length) { throw new Error('Sin componente no se ve'); }
            // Con componente y su método, sí; sin su método, no
            const con = funcionesVisibles(['za_mis_resultados'], falso([['resultados', { Componente: C }]]));
            if (con.length !== 1 || con[0].lugar !== 'pestana' || con[0].etiqueta !== 'Resultados') { throw new Error('Resultados no se detectó'); }
            if (funcionesVisibles([], falso([['resultados', { Componente: C }]])).length) { throw new Error('Sin su método no se ve'); }
            // Un registro puede cambiar el método que espera y el lugar
            const otro = funcionesVisibles(['za_mi_metodo'], falso([['cerrar_venta', { Componente: C, metodos: ['za_mi_metodo'], lugar: 'barra' }]]));
            if (otro.length !== 1 || otro[0].lugar !== 'barra') { throw new Error('No cambió el método ni el lugar'); }
            // Una función nueva del todo, y un lugar que no existe se ignora
            if (funcionesVisibles([], falso([['nueva', { Componente: C }]])).length !== 1) { throw new Error('Una nueva sin métodos debía verse'); }
            if (funcionesVisibles([], falso([['rara', { Componente: C, lugar: 'abajo' }]])).length) { throw new Error('Un lugar desconocido se ignora'); }
            // Todas las conocidas dicen qué método esperan y dónde van
            for (const f of FUNCIONES_CONOCIDAS) {
                if (!f.metodos.length || !f.metodos.every((m) => m.startsWith('za_')) || !['pestana', 'barra', 'caso', 'caja'].includes(f.lugar)) { throw new Error('Mal declarada: ' + f.id); }
            }
        """
        self.navegador(codigo)


@tagged('post_install', '-at_install')
class TestLasAyudasPurasEnElNavegador(PantallaCase):

    def test_el_formato_de_tiempos_fechas_y_la_hora_de_panama(self):
        self.cliente('Nora Formato', persona=self.persona)
        codigo = """
            await esperar(() => tarjetas().length === 1, 'la tarjeta');
            const f = modulo('formato');
            const igual = (real, esperado, que) => { if (real !== esperado) { throw new Error(que + ': salió «' + real + '» y se esperaba «' + esperado + '»'); } };
            const ahora = Date.UTC(2026, 11, 7, 15, 0, 0);   // lunes 10:00 en Panamá
            const antes = (min) => new Date(ahora - min * 60000).toISOString();
            igual(f.haceCuanto(antes(0), ahora), 'hace un momento', 'ahora');
            igual(f.haceCuanto(antes(1), ahora), 'hace un momento', 'un minuto');
            igual(f.haceCuanto(antes(5), ahora), 'hace 5 min', '5 min');
            igual(f.haceCuanto(antes(59), ahora), 'hace 59 min', '59 min');
            igual(f.haceCuanto(antes(60), ahora), 'hace 1 h', '1 h');
            igual(f.haceCuanto(antes(125), ahora), 'hace 2 h', '2 h');
            igual(f.haceCuanto(antes(24 * 60), ahora), 'hace 1 día', '1 día');
            igual(f.haceCuanto(antes(3 * 24 * 60 + 5), ahora), 'hace 3 días', '3 días');
            igual(f.haceCuanto(antes(-30), ahora), 'hace un momento', 'una hora del futuro (reloj corrido)');
            igual(f.haceCuanto(null, ahora), '', 'sin fecha');
            // La hora del selector es la de Panamá (UTC-5), no la del aparato
            igual(f.aCampoDeFecha('2026-12-07T13:00:00Z'), '2026-12-07T08:00', 'a campo');
            igual(f.aCampoDeFecha('2026-12-07T02:30:00Z'), '2026-12-06T21:30', 'a campo (el día anterior)');
            igual(f.deCampoDeFecha('2026-12-07T08:00'), '2026-12-07T13:00:00Z', 'de campo');
            igual(f.deCampoDeFecha(f.aCampoDeFecha('2027-01-02T04:05:00Z')), '2027-01-02T04:05:00Z', 'ida y vuelta');
            igual(f.deCampoDeFecha(''), '', 'vacío');
            igual(f.deCampoDeFecha('mañana'), '', 'no es una fecha');
            igual(f.deCampoDeFecha('2026-13-45T99:99'), '', 'fecha imposible');
            // De 1 minuto a 30 días (con dos minutos de margen en cada punta)
            const { min, max } = f.limitesParaProgramar(ahora);
            igual(min, '2026-12-07T10:02', 'mínimo');
            igual(max, '2027-01-06T09:58', 'máximo');
            igual(f.fechaDeDia('2027-01-05'), '05/01/27', 'día');
            igual(f.fechaDeDia(''), '', 'sin día');
            igual(f.filasDeLaCaja('', 2, 8, 48), 2, 'caja vacía');
            igual(f.filasDeLaCaja('a\\nb\\nc\\nd', 2, 8, 48), 4, 'cuatro líneas');
            igual(f.filasDeLaCaja('x'.repeat(500), 2, 8, 48), 8, 'tope de la caja');
            igual(f.inicialesDe('María Pérez'), 'MP', 'iniciales');
            // Los filtros de la pantalla son los mismos que cuenta el servidor
            // («todos» del servidor no es un botón: sin filtros ya se ven todos)
            igual(f.FILTROS.map((x) => x.clave).sort().join(), Object.keys(za().conteos).filter((k) => k !== 'todos').sort().join(), 'filtros contra conteos');
            // La ventana en corto de la tarjeta (boceto de Hillary)
            const v = (estado, minutos, nota = '') => ({ ventana_24h: { estado, nota, cierra_a_las: minutos === null ? null : new Date(Date.now() + minutos * 60000).toISOString() } });
            igual(f.ventanaCorta(v('abierta', 22 * 60 + 5)).texto, 'Ventana abierta · cierra en 22 h', 'abierta');
            igual(f.ventanaCorta(v('abierta', 110)).texto, 'Ventana cierra en 1 h 50 min', 'cierra pronto');
            igual(f.ventanaCorta(v('abierta', 110)).clase, 'o_urge', 'cierra pronto en rojo');
            igual(f.ventanaCorta(v('abierta', 40)).texto, 'Ventana cierra en 40 min', 'minutos');
            igual(f.ventanaCorta(v('cerrada', null)).texto, 'Ventana cerrada', 'cerrada');
            igual(f.ventanaCorta(v('cerrada', null, 'Se puede mandar una plantilla oficial.')).texto, 'Ventana cerrada · mandar plantilla', 'plantilla');
            igual(f.ventanaCorta({ ventana_24h: { estado: 'sin_chat_oficial' } }), null, 'sin chat oficial');
            igual(f.haceCorto(new Date(Date.now() - 3600 * 1000).toISOString()), 'hace 1 h', 'hace 1 h');
            igual(f.FILTROS_A_LA_VISTA.join(), 'mios,respondieron,calientes,ventana_abierta,cotizacion', 'el orden del dueño');
            igual(f.MOTIVOS_DE_DESCARTE.length, 5, 'motivos de descarte');
        """
        self.navegador(codigo)


@tagged('post_install', '-at_install')
class TestElCelularEnElNavegador(PantallaCase):

    def setUp(self):
        super().setUp()
        self.browser_size = '390x844'
        self.touch_enabled = True

    def test_el_celular_sin_desborde_con_tocables_de_44_px_y_una_cosa_a_la_vez(self):
        caso = self.cliente('Nina Celular', cotizar=True, persona=self.persona)
        self.la_zona_escribe(caso)
        self.el_cliente_contesta(caso, 'Hola, quiero la cama para el viernes', minutos=1)
        self.cliente('Omar Celular', persona=self.persona)
        codigo = """
            await esperar(() => tarjetas().length === 2, 'las dos tarjetas');
            sinScrollDeLado('la lista');
            const pantalla = document.querySelector('.o_za');
            if (!pantalla.classList.contains('o_estrecha')) { throw new Error('Debía verse en modo celular'); }
            // Sin encabezado, botón rojo ni cifras (2026-12-20): la lista empieza arriba; el cuerpo es lo que baja
            if (document.querySelector('.o_za_boton_rojo, .o_za_cifras, .o_za_encabezado')) { throw new Error('Arriba no va el botón rojo ni las cifras'); }
            if (!['auto', 'scroll'].includes(getComputedStyle(pantalla).overflowY)) { throw new Error('La pantalla no tiene su regla de scroll'); }
            // Todo lo tocable mide 44 px o más
            const chicos = [];
            const revisarTocables = (donde) => {
                for (const el of document.querySelectorAll('.o_za button, .o_za summary, .o_za input, .o_za textarea, .o_za a[href]')) {
                    if (!visible(el)) { continue; }
                    const r = el.getBoundingClientRect();
                    if (r.height < 43.5 || (el.tagName === 'BUTTON' && r.width < 43.5)) { chicos.push(donde + ': ' + (texto(el) || el.getAttribute('aria-label') || el.className).slice(0, 30) + ' ' + Math.round(r.width) + 'x' + Math.round(r.height)); }
                }
            };
            revisarTocables('lista');
            // Un cliente a pantalla completa: la lista se esconde
            await abrir('Nina Celular');
            if (visible(document.querySelector('.o_za_col_cola'))) { throw new Error('La lista debía esconderse con un cliente abierto'); }
            if (!visible(document.querySelector('.o_za_volver'))) { throw new Error('Falta volver'); }
            sinScrollDeLado('el cliente');
            await escribir(document.querySelector('#o_za_texto'), 'Claro que sí, te la separo para el viernes.');
            document.querySelector('.o_za_programar_boton').click();
            await esperar(() => document.querySelector('#o_za_cuando'), 'el selector para programar');
            sinScrollDeLado('el cliente programando');
            revisarTocables('cliente');
            document.querySelector('.o_za_descartar').click();
            await esperar(() => document.querySelector('.o_za_motivo'), 'los motivos');
            sinScrollDeLado('el cliente descartando');
            revisarTocables('motivos');
            if (chicos.length) { throw new Error('Tocables de menos de 44 px: ' + chicos.join(' | ')); }
            // La caja de escribir se queda a la vista (el chat baja por dentro)
            const caja = document.querySelector('.o_za_caja').getBoundingClientRect();
            if (caja.bottom > window.innerHeight + 1 || caja.top < 100) { throw new Error('La caja no está a la vista: ' + JSON.stringify(caja)); }
            // Volver regresa a la lista
            document.querySelector('.o_za_volver').click();
            await esperar(() => visible(document.querySelector('.o_za_col_cola')) && !document.querySelector('.o_za_detalle'), 'volver a la lista');
            sinScrollDeLado('la lista de vuelta');
            sinErrores();
        """
        self.navegador(codigo)

    def test_el_atras_del_telefono_cierra_el_cliente_en_vez_de_salir_de_la_pantalla(self):
        self.cliente('Paz Atrás', persona=self.persona)
        self.navegador("""
            await esperar(() => tarjetas().length === 1, 'la tarjeta');
            await abrir('Paz Atrás');
            history.back();
            await esperar(() => !document.querySelector('.o_za_detalle') && visible(document.querySelector('.o_za_col_cola')), 'que «atrás» cierre el cliente');
            if (!document.querySelector('.o_za')) { throw new Error('«Atrás» sacó a la persona de la pantalla'); }
            sinErrores();
        """)

    def test_los_filtros_y_los_numeros_caben_en_390_px(self):
        for n in range(3):
            self.cliente(f'Cliente largo {n}', persona=self.persona, cotizar=True)
        self.navegador("""
            await esperar(() => tarjetas().length === 3, 'las tarjetas');
            const chips = document.querySelector('.o_za_chips');
            // El segmentado cabe ENTERO (auditoría del 19 dic, E3): los cinco a la vista, sin deslizar de lado, ninguno cortado;
            // «Más filtros ▾» con el resto (formato.js › FILTROS)
            if (chips.querySelectorAll('.o_za_chip').length !== 5) { throw new Error('Debían verse cinco filtros en la fila'); }
            const caja = chips.getBoundingClientRect();
            for (const chip of chips.querySelectorAll('.o_za_chip')) {
                const r = chip.getBoundingClientRect();
                if (!visible(chip) || r.left < caja.left - 1 || r.right > caja.right + 1 || r.width < 56) { throw new Error('Un filtro no cabe: ' + texto(chip) + ' ' + JSON.stringify(r)); }
                if (r.height < 43.5) { throw new Error('Un filtro de menos de 44 px: ' + texto(chip)); }
            }
            if (chips.scrollWidth > chips.clientWidth + 1) { throw new Error('La fila de filtros se desliza de lado'); }
            for (const rotulo of chips.querySelectorAll('.o_za_chip_nombre')) {
                if (rotulo.scrollWidth > rotulo.clientWidth + 1) { throw new Error('El rótulo se corta: ' + texto(rotulo)); }
            }
            await abrirMasFiltros();
            if (document.querySelectorAll('.o_za_chip').length !== 12) { throw new Error('Debían estar los doce filtros'); }
            const menu = document.querySelector('.o_za_menu_filtros').getBoundingClientRect();
            if (menu.left < -1 || menu.right > window.innerWidth + 1) { throw new Error('El menú de filtros se sale: ' + JSON.stringify(menu)); }
            sinScrollDeLado('los filtros');
            // Prender uno y apagarlo con el dedo
            chips.querySelector('.o_za_chip[data-filtro=cotizacion]').click();
            await esperar(() => za().filtros.join() === 'cotizacion' && tarjetas().length === 3, 'Cotiz. prendido');
            chips.querySelector('.o_za_chip[data-filtro=cotizacion]').click();
            await esperar(() => za().filtros.length === 0, 'Cotiz. apagado');
            sinErrores();
        """)


@tagged('post_install', '-at_install')
class TestElModoNocheEnElNavegador(PantallaCase):

    LEIBLE = """
        const textos = [
            ['.o_za_pestana', 4.5], ['.o_za_ultimo', 4.5],
            ['.o_za_chip', 4.5], ['.o_za_cuenta', 4.5], ['.o_za_seccion_titulo', 4.5], ['.o_za_cliente', 4.5],
            ['.o_za_celular', 4.5], ['.o_za_hora_ultimo', 4.5], ['.o_za_atiende', 4.5], ['.o_za_valor', 4.5],
            ['.o_za_sin_leer', 4.5], ['.o_za_contacto', 4.5], ['.o_za_temp', 4.5], ['.o_za_total', 4.5],
        ];
        const detalle = [
            ['.o_za_detalle_titulo h2', 4.5], ['.o_za_detalle_titulo p', 4.5], ['.o_za_hecho', 4.5], ['.o_za_turno_texto', 4.5],
            ['.o_za_btn', 4.5], ['.o_za_msg_texto', 4.5], ['.o_za_msg_meta', 4.5], ['.o_za_aviso_sistema', 4.5],
            ['.o_za_oficial_rotulo', 4.5], ['.o_za_etiqueta_boton', 4.5], ['.o_za_etiqueta', 4.5], ['.o_za_ch_boton', 4.5],
            ['.o_za_datos dt', 4.5], ['.o_za_datos dd', 4.5], ['.o_za_menu_item', 4.5], ['.o_za_ficha_panel_cabeza h3', 4.5],
            ['.o_za_ficha_seccion h3', 4.5], ['.o_za_cotizacion_info span', 4.5], ['.o_za_ficha_celular', 4.5],
        ];
    """

    def sembrar(self):
        caso = self.cliente('Rosa Noche', cotizar=True, persona=self.persona)
        self.la_zona_escribe(caso)
        self.el_cliente_contesta(caso, 'Hola, ¿todavía la tienen?', minutos=1)
        self.cliente('Sara Noche', temperatura=CRM.FRIO, persona=self.persona, no_contactar=True)

    def recorrido(self, oscuro):
        return self.LEIBLE + """
            await esperar(() => tarjetas().length === 2, 'las tarjetas');
            const fondo = luz(getComputedStyle(document.querySelector('.o_za')).backgroundColor);
            const oscuro = __OSCURO__;
            if (oscuro ? fondo > 0.05 : fondo < 0.8) { throw new Error('El fondo no es el del modo ' + (oscuro ? 'noche' : 'claro') + ': ' + fondo); }
            if ((contraste(document.querySelector('.o_za_cliente'))) < 7) { throw new Error('El nombre del cliente debe leerse muy bien'); }
            await pausa(600);   // que terminen las transiciones de color (180 ms) del filtro elegido al abrir (ahora en la fila)
            const vistos = leible(textos);
            if (vistos < 20) { throw new Error('Se revisaron muy pocos textos: ' + vistos); }
            await abrir('Rosa Noche');
            document.querySelector('.o_za_ficha_datos').click();
            await esperar(() => document.querySelector('.o_za_lado_ficha .o_za_datos'), 'la ficha del cliente');
            document.querySelector('.o_za_ficha_historial').open = true;   // lo demás vive ahí, cerrado de fábrica
            document.querySelector('.o_za_programar_boton').click();
            await escribir(document.querySelector('#o_za_texto'), 'Sí, aquí la tengo para ti.');
            await pausa(200);
            leible(detalle);
            // El amarillo de la marca nunca toca el blanco: en claro, todo lo amarillo está dentro de algo azul
            const amarillo = 'rgb(254, 208, 15)';
            for (const el of document.querySelectorAll('.o_za *')) {
                if (!visible(el)) { continue; }
                const estilo = getComputedStyle(el);
                if (estilo.backgroundColor === amarillo && luz(fondoDe(el.parentElement)) > 0.5) { throw new Error('Amarillo sobre fondo claro: ' + el.className); }
            }
            document.querySelector('.o_za_descartar').click();
            await esperar(() => document.querySelector('.o_za_motivo'), 'los motivos');
            leible([['.o_za_motivo', 4.5]]);
            // «⋯» abierto también se lee.
            document.querySelector('.o_za_mas_acciones').click();
            await esperar(() => visible(document.querySelector('.o_za_menu_acciones')), 'el menú «⋯»');
            leible([['.o_za_menu_item', 4.5]]);
            sinErrores();
        """.replace('__OSCURO__', 'true' if oscuro else 'false')

    def test_de_dia_todo_se_lee_con_contraste_AA(self):
        self.sembrar()
        self.navegador(self.recorrido(False))

    def test_de_noche_el_fondo_es_oscuro_y_todo_se_lee_con_contraste_AA(self):
        self.sembrar()
        self.navegador(self.recorrido(True), cookies={'color_scheme': 'dark'})


@tagged('post_install', '-at_install')
class TestElDisenoEnLaComputadora(PantallaCase):
    """El azul es acento (botones primarios y el sello), no la superficie de la pantalla; todo con tintes suaves."""

    def test_sin_encabezado_y_el_azul_no_es_superficie(self):
        caso = self.cliente('Rita Diseño', cotizar=True, persona=self.persona)
        self.la_zona_escribe(caso)
        self.el_cliente_contesta(caso, 'Hola, ¿todavía hay en gris?', minutos=18)
        self.cliente('Saúl Diseño', persona=self.persona)
        self.navegador("""
            await esperar(() => tarjetas().length === 2, 'las tarjetas');
            // Sin encabezado (2026-12-20): la fila de pestañas va sobre la lista, clara y baja
            const fila = document.querySelector('.o_za_col_cola > .o_za_barra');
            if (document.querySelector('.o_za_encabezado, .o_za_lema, .o_za_boton_rojo')) { throw new Error('Ya no hay encabezado, saludo ni botón rojo'); }
            if (luz(getComputedStyle(fila).backgroundColor) < 0.8 || fila.getBoundingClientRect().height > 48) { throw new Error('La fila de pestañas: ' + getComputedStyle(fila).backgroundColor + ' ' + fila.getBoundingClientRect().height); }
            // El segmentado: una franja clara; ningún segmento es un bloque oscuro
            if (luz(getComputedStyle(document.querySelector('.o_za_chips')).backgroundColor) < 0.8) { throw new Error('El segmentado debía ser claro'); }
            for (const chip of document.querySelectorAll('.o_za_chips .o_za_chip')) {
                if (luz(fondoDe(chip)) < 0.8) { throw new Error('El filtro no es claro: ' + texto(chip)); }
            }
            // «Acaban de contestar»: título ligero, tarjeta con acento de 4 px y la hora en azul, sin fondo
            const titulo = document.querySelector('.o_za_seccion.o_urgente .o_za_seccion_titulo');
            if (!titulo || luz(getComputedStyle(titulo).backgroundColor) < 0.5 && getComputedStyle(titulo).backgroundColor !== 'rgba(0, 0, 0, 0)') { throw new Error('El título de «Acaban de contestar» no debía ser un bloque oscuro'); }
            const contesto = document.querySelector('.o_za_tarjeta.o_contesto .o_za_hora_ultimo');
            if (!contesto || getComputedStyle(contesto).backgroundColor !== 'rgba(0, 0, 0, 0)' || contraste(contesto) < 4.5) { throw new Error('La hora de quien contestó va en texto, legible'); }
            const acento = getComputedStyle(document.querySelector('.o_za_tarjeta.o_contesto'), '::before');
            if (acento.width !== '4px' || acento.backgroundColor === 'rgba(0, 0, 0, 0)') { throw new Error('Falta el acento de 4 px: ' + acento.width + ' ' + acento.backgroundColor); }
            // La tarjeta del boceto de Hillary (2026-12-19): blanca, con borde fino y esquinas redondeadas
            const tarjeta = tarjetas()[1];
            const estilo = getComputedStyle(tarjeta);
            if (estilo.borderBottomWidth !== '1px' || estilo.borderTopWidth !== '1px' || parseFloat(estilo.borderRadius) < 8) { throw new Error('La tarjeta: ' + estilo.borderBottomWidth + ' ' + estilo.borderRadius); }
            // Ningún bloque grande de azul sólido: el azul de relleno solo es de los botones primarios y los chips de identidad
            const azul = 'rgb(19, 64, 177)';
            const abiertos = [];
            for (const el of document.querySelectorAll('.o_za *')) {
                if (!visible(el) || getComputedStyle(el).backgroundColor !== azul) { continue; }
                const r = el.getBoundingClientRect();
                if (r.width * r.height > 9000 && !el.closest('.o_za_primario')) { abiertos.push(el.className + ' ' + Math.round(r.width) + 'x' + Math.round(r.height)); }
            }
            if (abiertos.length) { throw new Error('Bloques grandes de azul sólido: ' + abiertos.join(' | ')); }
            // Los estados son tintes suaves (fondo claro y letra oscura), no rellenos fuertes
            for (const chip of document.querySelectorAll('.o_za_temp')) {
                if (luz(getComputedStyle(chip).backgroundColor) < 0.5) { throw new Error('Un estado con relleno fuerte: ' + texto(chip)); }
            }
            sinErrores();
        """)

    def test_las_transiciones_son_cortas_y_se_apagan_con_menos_movimiento(self):
        self.cliente('Tomás Transición', persona=self.persona)
        self.navegador("""
            await esperar(() => tarjetas().length === 1, 'la tarjeta');
            const tarjeta = tarjetas()[0];
            const duraciones = getComputedStyle(tarjeta).transitionDuration.split(',').map((d) => parseFloat(d) * (d.includes('ms') ? 1 : 1000));
            if (!duraciones.length || duraciones.some((d) => d < 120 || d > 220)) { throw new Error('Las transiciones debían ser de 150 a 200 ms: ' + getComputedStyle(tarjeta).transitionDuration); }
            sinErrores();
        """)


@tagged('post_install', '-at_install')
class TestLaBarraInferiorEnElCelular(PantallaCase):

    def setUp(self):
        super().setUp()
        self.browser_size = '390x844'
        self.touch_enabled = True

    def sembrar(self):
        caso = self.cliente('Nora Pulgar', cotizar=True, persona=self.persona)
        self.la_zona_escribe(caso)
        self.el_cliente_contesta(caso, 'Hola, quiero la cama', minutos=2)
        self.cliente('Omar Pulgar', persona=self.persona)

    def test_la_barra_inferior_lleva_lo_principal_y_no_hay_encabezado(self):
        self.sembrar()
        # «Lote» solo sale con el envío masivo encendido (apagado de fábrica, decisión del dueño 2026-12-18)
        self.env['ir.config_parameter'].sudo().set_param('dcasa_zona_ataque.envio_masivo_encendido', '1')
        self.navegador("""
            await esperar(() => tarjetas().length === 2, 'las tarjetas');
            const nav = document.querySelector('.o_za_nav_inferior');
            if (!visible(nav)) { throw new Error('Falta la barra inferior'); }
            const r = nav.getBoundingClientRect();
            if (r.bottom > window.innerHeight + 1 || r.top < window.innerHeight - 140) { throw new Error('La barra no está abajo: ' + JSON.stringify(r)); }
            if (parseFloat(getComputedStyle(nav).borderTopLeftRadius) < 20) { throw new Error('La barra debía ser redondeada'); }
            if (document.querySelector('.o_za_barra')) { throw new Error('En el celular no hay pestañas arriba: solo la barra de abajo'); }
            const items = [...nav.querySelectorAll('.o_za_nav_item')];
            // Sin «Ráfaga» ni «Nuevo» (pedido del dueño, 2026-12-20).
            // Solo Clientes · Resultados (· Mis pedidos si están los choferes): «Lote» se abre desde su aviso (dueño, 2026-12-20).
            if (items.map(texto).filter((t) => t !== 'Mis pedidos').join(',') !== 'Clientes,Resultados') { throw new Error('La barra: ' + items.map(texto).join(',')); }
            for (const item of items) {
                const b = item.getBoundingClientRect();
                if (b.height < 43.5 || b.width < 43.5) { throw new Error('Tocable chico: ' + texto(item) + ' ' + b.width + 'x' + b.height); }
            }
            if (!items[0].classList.contains('o_activa')) { throw new Error('Clientes debía estar activa'); }
            // Sin encabezado, saludo, cifras ni botón rojo: la lista empieza arriba
            if (document.querySelector('.o_za_encabezado, .o_za_lema, .o_za_boton_rojo, .o_za_cifras')) { throw new Error('Arriba no va encabezado'); }
            if (document.querySelector('.o_za_buscador').getBoundingClientRect().top - document.querySelector('.o_za').getBoundingClientRect().top > 12) { throw new Error('La lista no empieza arriba'); }
            // Los cinco filtros caben en una fila (rejilla de cinco columnas, sin deslizar) y la página no se mueve de lado
            const fila = document.querySelector('.o_za_chips');
            if (getComputedStyle(fila).display !== 'grid') { throw new Error('El segmentado debía ser una rejilla'); }
            const tops = new Set([...fila.querySelectorAll('.o_za_chip')].map((f) => Math.round(f.getBoundingClientRect().top)));
            if (tops.size !== 1) { throw new Error('Los filtros no están en una fila'); }
            sinScrollDeLado('la lista con la barra inferior');
            // Resultados es una pestaña; Clientes regresa («Lote» ya no va en la barra de abajo: se abre desde su aviso)
            items[1].click();
            await esperar(() => document.querySelector('.o_za_pestana_cuerpo') && document.querySelector('.o_za_nav_item[data-nav=resultados].o_activa'), 'la pestaña de resultados');
            sinScrollDeLado('resultados');
            document.querySelector('.o_za_nav_item[data-nav=clientes]').click();
            await esperar(() => tarjetas().length === 2, 'volver a la lista');
            sinErrores();
        """)

    def test_con_un_cliente_abierto_tomar_y_cerrar_venta_al_frente_y_la_caja_compacta(self):
        """Boceto de Hillary (2026-12-19): «Tomar» y «Cerrar venta» grandes y a la vista, «⋯» con lo demás (nada en una
        hoja de «Más»), y la caja en una fila de chips con «+» y el botón redondo ➤."""
        self.sembrar()
        self.navegador("""
            await esperar(() => tarjetas().length === 2, 'las tarjetas');
            await abrir('Nora Pulgar');
            if (visible(document.querySelector('.o_za_nav_inferior'))) { throw new Error('Con un cliente abierto la barra inferior se va'); }
            if (document.querySelector('.o_za_mas_boton')) { throw new Error('Ya no hay hoja de «Más»'); }
            // Al frente, a la vista y del tamaño de un dedo.
            const cerrar = document.querySelector('.o_za_ficha_acciones .o_za_funcion_caso[data-funcion=cerrar_venta]');
            for (const b of [cerrar, document.querySelector('.o_za_mas_acciones')]) {
                if (!visible(b)) { throw new Error('No se ve: ' + texto(b)); }
                if (b.getBoundingClientRect().height < 43.5) { throw new Error('Tocable chico: ' + texto(b)); }
            }
            // La caja se queda a la vista; el ➤ es redondo
            const caja = document.querySelector('.o_za_caja').getBoundingClientRect();
            if (caja.bottom > window.innerHeight + 1) { throw new Error('La caja se sale'); }
            const enviar = document.querySelector('.o_za_enviar').getBoundingClientRect();
            if (enviar.width > 60 || enviar.height < 43.5) { throw new Error('El ➤ debía ser redondo y de 44 px o más'); }
            // «⋯»: Devolver y Descartar, con tocables de 44 px
            document.querySelector('.o_za_mas_acciones').click();
            await esperar(() => visible(document.querySelector('.o_za_menu_acciones')), 'el menú «⋯»');
            const menu = [...document.querySelectorAll('.o_za_menu_acciones button')].filter(visible);
            const nombres = menu.map(texto).join(',');
            for (const esperado of ['Devolver', 'Descartar']) { if (!nombres.includes(esperado)) { throw new Error('Falta «' + esperado + '» en «⋯»: ' + nombres); } }
            for (const b of menu) { if (b.getBoundingClientRect().height < 43.5) { throw new Error('Tocable chico en «⋯»: ' + texto(b)); } }
            sinScrollDeLado('el menú «⋯»');
            // Tocar fuera lo cierra
            document.querySelector('.o_za_menu_velo').click();
            await esperar(() => !visible(document.querySelector('.o_za_menu_acciones')), 'que se cierre «⋯»');
            // Elegir una acción la hace y cierra el menú
            document.querySelector('.o_za_mas_acciones').click();
            await esperar(() => visible(document.querySelector('.o_za_menu_acciones')), '«⋯» otra vez');
            aqui('.o_za_menu_acciones button', 'Descartar').click();
            await esperar(() => document.querySelector('.o_za_motivo') && !visible(document.querySelector('.o_za_menu_acciones')), 'los motivos y el menú cerrado');
            sinScrollDeLado('descartando');
            sinErrores();
        """)

    def test_sin_scroll_de_lado_a_360_px(self):
        self.browser_size = '360x740'
        self.sembrar()
        self.navegador("""
            await esperar(() => tarjetas().length === 2, 'las tarjetas');
            sinScrollDeLado('la lista a 360');
            const items = [...document.querySelectorAll('.o_za_nav_item')];
            for (const item of items) { const b = item.getBoundingClientRect(); if (b.width < 43.5 || b.right > window.innerWidth + 1) { throw new Error('La barra se sale a 360: ' + texto(item)); } }
            await abrir('Nora Pulgar');
            sinScrollDeLado('el cliente a 360');
            document.querySelector('.o_za_mas_acciones').click();
            await esperar(() => visible(document.querySelector('.o_za_menu_acciones')), 'el menú «⋯»');
            sinScrollDeLado('el menú «⋯» a 360');
            document.querySelector('.o_za_menu_velo').click();
            document.querySelector('.o_za_caja_mas_boton').click();
            await esperar(() => visible(document.querySelector('.o_za_ch_chips.o_cajon_abierto')), 'la hoja del «+»');
            sinScrollDeLado('la hoja del «+» a 360');
            sinErrores();
        """)
