"""Premios fáciles de canjear (2026-12-03): el catálogo por niveles con candados, «Pedir», el ticket y los movimientos
por mes.

Las pruebas arman su propio catálogo (pausan los premios de arranque) para que las cuentas no dependan de cuáles
premios tenga la tienda. Lo que el socio puede USAR sale siempre de ``_dcasa_saldo_canjeable`` (misiones.py): un socio
con puntos de misiones y sin compras ve todo con candado.
"""
import os
import re
from datetime import datetime
from unittest.mock import patch

from odoo import fields
from odoo.tests import HttpCase, tagged

from ..models import reglas as R
from ..models.premios import MESES_A_LA_VISTA, NIVELES_MAXIMOS, fecha_del_ticket, niveles_de_precios
from .common import SociosCommon

PIN = '482915'


class CatalogoCommon(SociosCommon):

    def setUp(self):
        super().setUp()
        self.Premio = self.env['dcasa.premio']
        self.Premio.search([('libre', '=', False)]).write({'active': False})
        self.padrino._dcasa_guardar_pin(PIN)   # la socia de las pruebas: ya entró al programa

    def premio(self, puntos, nombre=None, **extra):
        return self.Premio.create(dict({'name': nombre or f'Premio de {puntos}', 'tipo': 'producto',
                                        'puntos': puntos}, **extra))

    def dar_puntos(self, puntos, socio=None):
        """Puntos que se pueden usar enseguida (un ajuste de Gerencia, no una misión)."""
        self.env['dcasa.movimiento']._asentar(socio or self.padrino, 'ajuste', puntos, 'test', motivo='Saldo de prueba')

    def dar_mision(self, puntos, socio=None):
        self.env['dcasa.movimiento']._asentar(socio or self.padrino, 'mision', puntos, 'test', mision='registro',
                                             motivo='Misión: registrarte en el programa')

    def catalogo(self, socio=None):
        return self.Premio._dcasa_catalogo_por_niveles(socio)

    @staticmethod
    def estados(catalogo):
        return {tarjeta['premio'].name: tarjeta['estado']
                for nivel in catalogo['niveles'] for tarjeta in nivel['tarjetas']}


@tagged('post_install', '-at_install')
class TestNiveles(CatalogoCommon):
    """Las pestañas «Hasta N pts» salen de los precios de los premios que hay."""

    def test_los_techos_salen_de_los_precios(self):
        self.assertEqual(niveles_de_precios([]), [], 'Sin premios no hay pestañas')
        self.assertEqual(niveles_de_precios([800]), [800], 'Un premio: una pestaña con su precio')
        self.assertEqual(niveles_de_precios([800, 800, 800]), [800], 'Tres premios al mismo precio: una')
        self.assertEqual(niveles_de_precios([300, 900]), [900])
        self.assertEqual(niveles_de_precios([900, 300, 4000]), [900, 4000])
        self.assertEqual(niveles_de_precios([400, 500, 1000, 2500, 5000, 10000]), [500, 2500, 10000])
        self.assertEqual(niveles_de_precios([400, 500, 1000, 1200, 2500, 3500, 4800, 5000, 10000]),
                         [1000, 2500, 4800, 10000])
        self.assertEqual(niveles_de_precios([0, -5, None, 700]), [700], 'Un precio que no es precio no cuenta')

    def test_nunca_mas_pestanas_de_las_que_caben_y_ninguna_cifra_inventada(self):
        precios = list(range(150, 150 * 40, 150))
        techos = niveles_de_precios(precios)
        self.assertEqual(len(techos), NIVELES_MAXIMOS)
        self.assertEqual(techos, sorted(techos))
        self.assertEqual(techos[-1], max(precios), 'El último techo es el premio más caro')
        self.assertLessEqual(set(techos), set(precios), 'Cada techo es el precio de un premio que existe')

    def test_sin_premios_no_hay_niveles(self):
        catalogo = self.catalogo(self.padrino)
        self.assertEqual(catalogo['niveles'], [])
        self.assertEqual(catalogo['meta'], {'siguiente': None, 'alcanza': ''})

    def test_un_solo_premio_un_solo_nivel(self):
        unico = self.premio(800)
        niveles = self.catalogo()['niveles']
        self.assertEqual(len(niveles), 1)
        self.assertEqual((niveles[0]['techo'], niveles[0]['titulo'], niveles[0]['ancla']),
                         (800, 'Hasta 800 pts', 'nivel-1'))
        self.assertEqual([tarjeta['premio'] for tarjeta in niveles[0]['tarjetas']], [unico])

    def test_cada_premio_cae_en_su_nivel_y_en_el_orden_del_tablero(self):
        precios = (400, 500, 1000, 1200, 2500, 3500, 4800, 5000, 10000)
        premios = self.Premio.browse([self.premio(puntos).id for puntos in precios])
        niveles = self.catalogo()['niveles']
        self.assertEqual([nivel['titulo'] for nivel in niveles],
                         ['Hasta 1,000 pts', 'Hasta 2,500 pts', 'Hasta 4,800 pts', 'Hasta 10,000 pts'])
        repartidos = [tarjeta['premio'].puntos for nivel in niveles for tarjeta in nivel['tarjetas']]
        self.assertEqual(sorted(repartidos), sorted(precios), 'Cada premio sale una vez, ni más ni menos')
        piso = 0
        for nivel in niveles:
            for tarjeta in nivel['tarjetas']:
                self.assertTrue(piso < tarjeta['premio'].puntos <= nivel['techo'])
            piso = nivel['techo']
        # Dentro de la pestaña manda lo que Gerencia ordenó arrastrando (sequence), no el precio.
        premios.filtered(lambda premio: premio.puntos == 1000).sequence = 1
        premios.filtered(lambda premio: premio.puntos == 400).sequence = 5
        primero = self.catalogo()['niveles'][0]
        self.assertEqual([tarjeta['premio'].puntos for tarjeta in primero['tarjetas']], [1000, 400, 500])

    def test_lo_que_no_se_puede_pedir_no_sale(self):
        reglas = R.cargar_reglas()
        minimo = reglas['canje']['saldoMinimoParaCanjear']
        self.premio(minimo - 100, 'Descuento muerto', tipo='descuento', valor=1)
        self.premio(900, 'Agotado', stock_limitado=True, stock=0)
        self.premio(900, 'Pausado', active=False)
        self.premio(900, 'De vendedores', para_vendedores=True, costo=0)
        bueno = self.premio(minimo, 'Descuento bueno', tipo='descuento', valor=5)
        catalogo = self.catalogo()
        self.assertEqual(catalogo['premios'], bueno)
        self.assertEqual(list(self.estados(catalogo)), ['Descuento bueno'])
        with self.reglas_con(canje__saldoMinimoParaCanjear=None):
            self.assertIn('Descuento muerto', self.estados(self.catalogo()), 'El mínimo sale de puntos.json')


@tagged('post_install', '-at_install')
class TestCandados(CatalogoCommon):
    """El candado mira lo que el socio puede USAR hoy, no su saldo."""

    def setUp(self):
        super().setUp()
        self.barato = self.premio(300, 'Barato')
        self.medio = self.premio(900, 'Medio')
        self.caro = self.premio(4000, 'Caro')

    def test_el_visitante_no_tiene_saldo_ni_candados(self):
        catalogo = self.catalogo()
        self.assertEqual(set(self.estados(catalogo).values()), {'entrar'})
        self.assertEqual(catalogo['meta'], {'siguiente': None, 'alcanza': ''})
        self.assertTrue(all(tarjeta['faltan'] == 0 and not tarjeta['canje']
                            for nivel in catalogo['niveles'] for tarjeta in nivel['tarjetas']))

    def test_le_alcanza_para_unos_y_candado_en_los_demas(self):
        self.dar_puntos(1000)
        catalogo = self.catalogo(self.padrino)
        self.assertEqual(self.estados(catalogo), {'Barato': 'pedir', 'Medio': 'pedir', 'Caro': 'candado'})
        faltan = {tarjeta['premio'].name: tarjeta['faltan']
                  for nivel in catalogo['niveles'] for tarjeta in nivel['tarjetas']}
        self.assertEqual(faltan, {'Barato': 0, 'Medio': 0, 'Caro': 3000})
        self.assertEqual([nivel['alcanza'] for nivel in catalogo['niveles']], [2, 0])
        self.assertEqual(catalogo['meta'], {
            'siguiente': {'premio': 'Caro', 'puntos': 4000, 'faltan': 3000, 'porcentaje': 25}, 'alcanza': 'Medio'})

    def test_solo_puntos_de_misiones_todo_con_candado(self):
        """Tiene saldo, pero es de misiones y todavía no compra: no puede usar nada, así que todo va con candado."""
        self.dar_mision(1000)
        self.assertEqual((self.padrino.dcasa_saldo, self.padrino._dcasa_saldo_canjeable()), (1000, 0))
        catalogo = self.catalogo(self.padrino)
        self.assertEqual(set(self.estados(catalogo).values()), {'candado'})
        self.assertEqual({tarjeta['faltan'] for nivel in catalogo['niveles'] for tarjeta in nivel['tarjetas']},
                         {300, 900, 4000}, 'Le falta el premio entero: sus puntos de misiones todavía no cuentan')
        self.assertEqual(catalogo['meta']['siguiente']['premio'], 'Barato')
        self.assertEqual(catalogo['meta']['siguiente']['porcentaje'], 0)
        self.assertEqual(catalogo['meta']['alcanza'], '')
        # Con su primera compra que suma puntos, el candado se abre.
        self.factura(partner=self.padrino)
        canjeable = self.padrino._dcasa_saldo_canjeable()
        self.assertEqual(canjeable, self.padrino.dcasa_saldo)
        self.assertEqual(self.estados(self.catalogo(self.padrino)),
                         {'Barato': 'pedir', 'Medio': 'pedir', 'Caro': 'candado'})

    def test_un_premio_ya_pedido_lleva_a_su_ticket(self):
        self.dar_puntos(1000)
        canje = self.env['dcasa.canje']._pedir(self.padrino, self.barato)
        catalogo = self.catalogo(self.padrino)
        self.assertEqual(self.estados(catalogo), {'Barato': 'pedido', 'Medio': 'candado', 'Caro': 'candado'},
                         'Con los 700 que le quedan ya no le alcanza para el de 900')
        tarjeta = catalogo['niveles'][0]['tarjetas'][0]
        self.assertEqual(tarjeta['canje'], canje)
        ticket = canje._dcasa_ticket()
        self.assertEqual((ticket['codigo'], ticket['url'], ticket['premio'], ticket['puntos'], ticket['pendiente']),
                         (canje.codigo, f'/socios/canjes/{canje.codigo}', 'Barato', 300, True))
        self.assertEqual(ticket['vence'], fecha_del_ticket(canje.expira_en))
        self.assertTrue(ticket['producto'])
        self.assertEqual(self.env['dcasa.canje']._dcasa_pendiente_de(self.padrino, self.barato), canje)
        self.assertFalse(self.env['dcasa.canje']._dcasa_pendiente_de(self.padrino, self.medio))

    def test_la_meta_cuando_ya_le_alcanza_para_todo(self):
        self.dar_puntos(5000)
        self.assertEqual(self.Premio._dcasa_meta(self.padrino._dcasa_saldo_canjeable()),
                         {'siguiente': None, 'alcanza': 'Caro'})

    def test_la_fecha_del_ticket_va_en_hora_de_panama(self):
        # 6 de diciembre de 2026 (domingo), 06:21 UTC = 1:21 a. m. en Panamá.
        self.assertEqual(fecha_del_ticket(datetime(2026, 12, 6, 6, 21)), 'domingo 6 de diciembre, 1:21 a. m.')
        # 02:05 UTC del lunes 7 todavía es la noche del domingo 6 en Panamá.
        self.assertEqual(fecha_del_ticket(datetime(2026, 12, 7, 2, 5)), 'domingo 6 de diciembre, 9:05 p. m.')
        self.assertEqual(fecha_del_ticket(datetime(2026, 12, 5, 17, 0)), 'sábado 5 de diciembre, 12:00 p. m.')
        self.assertEqual(fecha_del_ticket(False), '')


@tagged('post_install', '-at_install')
class TestMovimientosPorMes(CatalogoCommon):
    """↑ Sumados / ↓ Canjeados por mes de Panamá, con lo devuelto ya descontado. Todo sale del libro."""

    def setUp(self):
        super().setUp()
        self.diez = self.premio(1000, 'Diez')
        self.numero = 0

    def asentar(self, tipo, puntos, cuando, **extra):
        extra.setdefault('motivo', f'{tipo} de prueba')
        return self.env['dcasa.movimiento']._asentar(self.padrino, tipo, puntos, 'test', ocurrido_en=cuando, **extra)

    def canje(self, puntos, cuando, devuelto=None):
        """Un premio pedido el día ``cuando`` (y devuelto el día ``devuelto``, si se canceló o venció)."""
        self.numero += 1
        canje = self.env['dcasa.canje'].sudo().create({
            'codigo': f'MES{self.numero:03d}', 'partner_id': self.padrino.id, 'premio_id': self.diez.id,
            'premio_nombre': 'Diez', 'puntos': puntos, 'estado': 'cancelado' if devuelto else 'entregado',
            'solicitado_en': cuando, 'expira_en': cuando})
        pedido = self.asentar('canje', -puntos, cuando, canje_id=canje.id, motivo='Pediste: Diez')
        if devuelto:
            self.asentar('reverso', puntos, devuelto, canje_id=canje.id, reversa_id=pedido.id,
                         motivo='Lo cancelaste tú.')
        return canje

    def meses(self, ahora=datetime(2026, 12, 15, 15, 0), **extra):
        with patch.object(fields.Datetime, 'now', return_value=ahora):
            return self.padrino._dcasa_movimientos_por_mes(**extra)

    def test_sin_movimientos(self):
        self.assertEqual(self.meses(), [])

    def test_sumados_y_canjeados_con_lo_devuelto_ya_neto(self):
        self.asentar('compra', 640, datetime(2026, 10, 5, 15, 0))
        self.canje(500, datetime(2026, 10, 10, 15, 0), devuelto=datetime(2026, 10, 11, 15, 0))   # cancelado
        self.canje(300, datetime(2026, 10, 20, 15, 0))                                           # usado
        self.asentar('referido', 500, datetime(2026, 11, 3, 15, 0))
        self.canje(1000, datetime(2026, 11, 12, 15, 0))
        antes = self.env['dcasa.movimiento'].search_count([])
        noviembre, octubre = self.meses()
        self.assertEqual((octubre['anio'], octubre['mes'], noviembre['mes']), (2026, 10, 11), 'El más reciente primero')
        self.assertEqual((octubre['sumados'], octubre['canjeados'], octubre['descontados']), (640, 300, 0),
                         'El premio cancelado devolvió sus puntos: ni canjeado ni sumado')
        self.assertEqual([movimiento['puntos'] for movimiento in octubre['movimientos']], [-300, 500, -500, 640],
                         'Pero sus dos renglones siguen a la vista: el libro no esconde nada')
        self.assertEqual((noviembre['sumados'], noviembre['canjeados']), (500, 1000))
        self.assertEqual(octubre['movimientos'][-1]['dia'].isoformat(), '2026-10-05')
        self.assertEqual(self.env['dcasa.movimiento'].search_count([]), antes, 'Solo lee')
        # El saldo sigue siendo la suma del libro: lo sumado menos lo canjeado.
        self.assertEqual(self.padrino.dcasa_saldo, 640 + 500 - 300 - 1000)

    def test_un_premio_devuelto_al_mes_siguiente_no_cuenta_en_ninguno(self):
        """Pedido el 30 de noviembre y vencido el 2 de diciembre: no fue un canje ni es un ingreso."""
        self.asentar('compra', 2000, datetime(2026, 11, 2, 15, 0))
        self.canje(200, datetime(2026, 11, 30, 20, 0), devuelto=datetime(2026, 12, 2, 20, 0))
        diciembre, noviembre = self.meses()
        self.assertEqual((noviembre['sumados'], noviembre['canjeados']), (2000, 0))
        self.assertEqual((diciembre['sumados'], diciembre['canjeados'], diciembre['descontados']), (0, 0, 0))
        self.assertEqual([movimiento['puntos'] for movimiento in diciembre['movimientos']], [200])

    def test_lo_que_baja_el_saldo_sin_ser_un_premio_va_aparte(self):
        compra = self.asentar('compra', 100, datetime(2026, 12, 3, 15, 0))
        self.asentar('reverso', -100, datetime(2026, 12, 4, 15, 0), reversa_id=compra.id, motivo='Se anuló la compra')
        self.asentar('ajuste', -50, datetime(2026, 12, 5, 15, 0), motivo='Corrección')
        self.asentar('ajuste', 400, datetime(2026, 12, 1, 15, 0), motivo='Saldo migrado')
        (diciembre,) = self.meses()
        self.assertEqual((diciembre['sumados'], diciembre['canjeados'], diciembre['descontados']), (500, 0, 150))

    def test_los_meses_son_los_de_panama(self):
        # 1 de noviembre a las 03:00 UTC todavía es 31 de octubre (10 p. m.) en La Chorrera.
        self.asentar('compra', 70, datetime(2026, 11, 1, 3, 0))
        (octubre,) = self.meses()
        self.assertEqual((octubre['anio'], octubre['mes']), (2026, 10))
        self.assertEqual(octubre['movimientos'][0]['dia'].isoformat(), '2026-10-31')

    def test_el_mes_en_curso_y_el_tope_de_meses(self):
        for mes in (8, 9, 10, 11, 12):
            self.asentar('compra', mes, datetime(2026, mes, 10, 15, 0))
        meses = self.meses()
        self.assertEqual([mes['mes'] for mes in meses], [12, 11, 10, 9, 8])
        self.assertEqual([mes['actual'] for mes in meses], [True, False, False, False, False])
        self.assertFalse(self.meses(ahora=datetime(2027, 1, 20, 15, 0))[0]['actual'], 'En enero, diciembre ya pasó')
        self.assertEqual([mes['mes'] for mes in self.meses(meses=2)], [12, 11])
        self.assertGreaterEqual(MESES_A_LA_VISTA, 12, 'Al menos un año a la vista')

    def test_un_canje_viejo_sin_ficha_de_canje_tambien_cuenta(self):
        """Asientos migrados: un «canje» sin su canje y su devolución se reconocen por el asiento que anulan."""
        viejo = self.asentar('canje', -150, datetime(2026, 9, 5, 15, 0), motivo='Canje migrado')
        self.asentar('canje', -250, datetime(2026, 9, 6, 15, 0), motivo='Canje migrado')
        self.asentar('reverso', 150, datetime(2026, 9, 7, 15, 0), reversa_id=viejo.id, motivo='Devuelto')
        (septiembre,) = self.meses()
        self.assertEqual((septiembre['sumados'], septiembre['canjeados'], septiembre['descontados']), (0, 250, 0))


@tagged('post_install', '-at_install')
class TestCatalogoHttp(HttpCase):
    """De punta a punta, como el navegador: el catálogo, «Pedir», el ticket y cancelar."""

    def setUp(self):
        super().setUp()
        patcher = patch.dict(os.environ, {'DCASA_PIN_PEPPER': 'pimienta-de-prueba'})
        patcher.start()
        self.addCleanup(patcher.stop)
        self.env = self.env(context=dict(self.env.context, tracking_disable=True))
        self.Premio = self.env['dcasa.premio']
        self.Premio.search([('libre', '=', False)]).write({'active': False})
        self.barato = self.Premio.create({'name': 'Cojín de prueba', 'tipo': 'producto', 'puntos': 300})
        self.medio = self.Premio.create({'name': 'Lámpara de prueba', 'tipo': 'producto', 'puntos': 900})
        self.caro = self.Premio.create({'name': 'Sillón de prueba', 'tipo': 'producto', 'puntos': 4000})
        self.socia = self.socio('Lucía Catálogo', '6200-0001')
        self.asentar(self.socia, 'ajuste', 1000)
        self.authenticate(None, None)

    # --- Como el navegador ----------------------------------------------------------------

    def socio(self, nombre, celular):
        ficha = self.env['res.partner'].create({'name': nombre, 'phone': celular})
        ficha._dcasa_asegurar_ficha()
        ficha._dcasa_guardar_pin(PIN)
        return ficha

    def asentar(self, socio, tipo, puntos, **extra):
        extra.setdefault('motivo', 'Saldo de prueba')
        self.env['dcasa.movimiento']._asentar(socio, tipo, puntos, 'test', **extra)

    def csrf(self):
        return re.search(r'csrf_token: "([^"]+)"', self.url_open('/socios/terminos').text).group(1)

    def post(self, url, **datos):
        datos['csrf_token'] = self.csrf()
        return self.url_open(url, data=datos)

    def entrar(self, celular='6200-0001'):
        return self.post('/socios/entrar', celular=celular, pin=PIN)

    def canjes(self, socio=None):
        self.env.invalidate_all()
        return self.env['dcasa.canje'].search([('partner_id', '=', (socio or self.socia).id)])

    @staticmethod
    def ruta(respuesta):
        return '/' + respuesta.url.split('://', 1)[-1].split('/', 1)[-1].split('?')[0].rstrip('/')

    # --- El visitante -----------------------------------------------------------------------

    def test_el_visitante_ve_el_catalogo_sin_el_saldo_de_nadie(self):
        otra = self.socio('Rosa Reservada', '6200-0002')
        self.asentar(otra, 'ajuste', 7777)
        respuesta = self.url_open('/socios/premios')
        pagina = respuesta.text
        self.assertEqual(respuesta.status_code, 200)
        for nombre in ('Cojín de prueba', 'Lámpara de prueba', 'Sillón de prueba'):
            self.assertIn(nombre, pagina)
        self.assertIn('Hasta 900 pts', pagina)
        self.assertIn('Hasta 4,000 pts', pagina)
        self.assertEqual(pagina.count('Entra para pedirlo'), 3)
        for secreto in ('7,777', '1,000', otra.dcasa_socio_codigo, self.socia.dcasa_socio_codigo, 'Rosa', 'Lucía',
                        'Puntos que puedes usar ahora', 'Te faltan', 'o_dcasa_premio_candado', 'name="premio_id"',
                        '<progress'):
            self.assertNotIn(secreto, pagina)
        # Pedir exige sesión: sin ella no se crea nada.
        self.post('/socios/canjear', premio_id=self.barato.id, volver='premios')
        self.assertFalse(self.env['dcasa.canje'].search([('premio_id', '=', self.barato.id)]))

    def test_sin_premios_y_con_uno_solo(self):
        (self.barato | self.medio | self.caro).write({'active': False})
        self.assertIn('Pronto habrá premios en el catálogo.', self.url_open('/socios/premios').text)
        self.medio.active = True
        pagina = self.url_open('/socios/premios').text
        self.assertIn('Hasta 900 pts', pagina)
        self.assertNotIn('o_dcasa_premios_nivel_pestana', pagina, 'Con un solo nivel no hacen falta pestañas')

    # --- La socia ---------------------------------------------------------------------------

    def test_la_socia_ve_lo_que_puede_usar_la_barra_y_los_candados(self):
        self.entrar()
        respuesta = self.url_open('/socios/premios')
        pagina = respuesta.text
        self.assertIn('Puntos que puedes usar ahora', pagina)
        self.assertIn('>1,000<', pagina)
        self.assertEqual(pagina.count('o_dcasa_premio_candado_marca'), 1, 'Solo el que no alcanza lleva candado')
        self.assertIn('Te faltan <strong>3,000</strong>', pagina)
        self.assertEqual(pagina.count('name="premio_id"'), 2, 'Dos se pueden pedir')
        self.assertEqual(pagina.count('Sí, pedirlo'), 2)
        self.assertNotIn('confirm(', pagina, 'La confirmación va en la tarjeta, sin ventanas del navegador')
        self.assertIn('<progress class="o_dcasa_premios_barra" max="100" value="25"', pagina)
        self.assertIn('Ya te alcanza para <strong>Lámpara de prueba</strong>', pagina)
        self.assertIn('href="#nivel-1"', pagina)
        self.assertIn('id="nivel-2"', pagina)
        self.assertNotIn('Tus puntos de misiones', pagina, 'Sin misiones no se habla del candado de misiones')
        self.assertEqual(respuesta.headers.get('Cache-Control'), 'no-store', 'Es la página de una persona')

    def test_solo_puntos_de_misiones_ve_todo_con_candado_y_no_puede_pedir(self):
        nuevo = self.socio('Nico Nuevo', '6200-0003')
        self.asentar(nuevo, 'mision', 1000, mision='registro', motivo='Misión: registrarte en el programa')
        self.entrar('6200-0003')
        pagina = self.url_open('/socios/premios').text
        self.assertIn('Puntos que puedes usar ahora', pagina)
        self.assertIn('<div class="o_dcasa_socios_saldo_n">0</div>', pagina)
        self.assertIn('Tienes\n                            <strong>1,000</strong> puntos en total', pagina)
        self.assertIn('después\n                            de tu primera compra que sume puntos', pagina)
        self.assertEqual(pagina.count('o_dcasa_premio_candado_marca'), 3, 'Todo con candado')
        self.assertNotIn('name="premio_id"', pagina)
        self.assertIn('Te faltan <strong>300</strong>', pagina, 'Le falta el premio entero')
        # Y aunque mande el formulario a mano, el servidor no se lo da.
        respuesta = self.post('/socios/canjear', premio_id=self.barato.id, volver='premios')
        self.assertEqual(self.ruta(respuesta), '/socios/premios')
        self.assertIn('Tus puntos de misiones se pueden usar después de tu primera compra', respuesta.text)
        self.assertFalse(self.canjes(nuevo))
        self.assertEqual(nuevo.dcasa_saldo, 1000)

    def test_pedir_lleva_al_ticket_y_dos_toques_descuentan_una_sola_vez(self):
        self.entrar()
        respuesta = self.post('/socios/canjear', premio_id=self.barato.id, volver='premios')
        canje = self.canjes()
        self.assertEqual(len(canje), 1)
        self.assertEqual(self.ruta(respuesta), f'/socios/canjes/{canje.codigo}')
        ticket = respuesta.text
        self.assertIn(f'<p class="o_dcasa_ticket_codigo">{canje.codigo}</p>', ticket)
        self.assertIn('Cojín de prueba', ticket)
        self.assertIn('Recógelo en la tienda', ticket)
        self.assertIn(f'Muéstralo en la tienda antes del <strong>{fecha_del_ticket(canje.expira_en)}</strong>', ticket)
        self.assertIn(f'action="/socios/canjes/{canje.codigo}/cancelar"', ticket)
        self.assertEqual(respuesta.headers.get('Cache-Control'), 'no-store')
        self.assertEqual(self.socia.dcasa_saldo, 700)
        # El segundo toque (un celular lento, dos dedos): mismo ticket, ni otro canje ni otro descuento.
        otra_vez = self.post('/socios/canjear', premio_id=self.barato.id, volver='premios')
        self.assertEqual(self.ruta(otra_vez), f'/socios/canjes/{canje.codigo}')
        self.assertEqual(len(self.canjes()), 1)
        self.assertEqual(self.socia.dcasa_saldo, 700)
        self.assertEqual(self.env['dcasa.movimiento'].search_count(
            [('partner_id', '=', self.socia.id), ('tipo', '=', 'canje')]), 1)
        # El catálogo ya lo sabe: lleva al código en vez de ofrecer pedirlo otra vez.
        catalogo = self.url_open('/socios/premios').text
        self.assertIn('Ya lo pediste: ver mi código', catalogo)
        self.assertIn(f'href="/socios/canjes/{canje.codigo}"', catalogo)
        self.assertIn('Mis premios', catalogo)
        self.assertEqual(catalogo.count('name="premio_id"'), 0, 'Con 700 ya no le alcanza para el de 900')

    def test_un_descuento_se_usa_al_pagar(self):
        minimo = R.cargar_reglas()['canje']['saldoMinimoParaCanjear']
        descuento = self.Premio.create({'name': 'Descuento de prueba', 'tipo': 'descuento', 'puntos': minimo,
                                        'valor': 5})
        self.entrar()
        ticket = self.post('/socios/canjear', premio_id=descuento.id, volver='premios').text
        self.assertIn('Úsalo al pagar en la tienda', ticket)
        self.assertNotIn('Recógelo en la tienda', ticket)

    def test_si_no_le_alcanza_no_se_pide(self):
        self.entrar()
        respuesta = self.post('/socios/canjear', premio_id=self.caro.id, volver='premios')
        self.assertEqual(self.ruta(respuesta), '/socios/premios')
        self.assertIn('Te faltan 3,000 puntos para ese premio.', respuesta.text)
        self.assertFalse(self.canjes())
        self.assertEqual(self.socia.dcasa_saldo, 1000)

    def test_un_premio_que_ya_no_existe_avisa_sin_romperse(self):
        self.entrar()
        for premio_id in ('999999999', 'abc', ''):
            with self.subTest(premio_id=premio_id):
                respuesta = self.post('/socios/canjear', premio_id=premio_id, volver='premios')
                self.assertEqual(respuesta.status_code, 200)
                self.assertIn('Ese premio ya no está disponible', respuesta.text)
        self.assertFalse(self.canjes())

    # --- El ticket --------------------------------------------------------------------------

    def test_el_ticket_es_solo_de_su_dueno(self):
        canje = self.env['dcasa.canje']._pedir(self.socia, self.barato)
        url = f'/socios/canjes/{canje.codigo}'
        # Sin sesión: a entrar, sin enseñar nada.
        anonimo = self.url_open(url)
        self.assertEqual(self.ruta(anonimo), '/socios')
        self.assertNotIn(canje.codigo, anonimo.text)
        # Otra socia: igual que un código que no existe.
        self.socio('Rosa Reservada', '6200-0002')
        self.entrar('6200-0002')
        self.assertEqual(self.url_open(url).status_code, 404)
        self.assertEqual(self.url_open('/socios/canjes/ZZZZZZ').status_code, 404)
        self.assertEqual(canje.estado, 'solicitado')
        # Su dueña, también si lo escribe en minúsculas.
        self.post('/socios/salir')
        self.entrar()
        propio = self.url_open(f'/socios/canjes/{canje.codigo.lower()}')
        self.assertEqual(propio.status_code, 200)
        self.assertIn(canje.codigo, propio.text)

    def test_cancelar_desde_el_ticket_devuelve_los_puntos(self):
        self.entrar()
        self.post('/socios/canjear', premio_id=self.barato.id, volver='premios')
        canje = self.canjes()
        cancelado = self.post(f'/socios/canjes/{canje.codigo}/cancelar', volver='premios')
        self.assertEqual(self.ruta(cancelado), '/socios/premios')
        self.assertIn('cancelaste el premio y tus puntos volvieron', cancelado.text)
        self.env.invalidate_all()
        self.assertEqual(canje.estado, 'cancelado')
        self.assertEqual(self.socia.dcasa_saldo, 1000)
        asientos = self.env['dcasa.movimiento'].search([('canje_id', '=', canje.id)])
        self.assertEqual(sorted(asientos.mapped('puntos')), [-300, 300], 'El libro no se edita: asiento contrario')
        # El ticket viejo lo dice, y ya no ofrece cancelar otra vez.
        despues = self.url_open(f'/socios/canjes/{canje.codigo}').text
        self.assertIn('Cancelado', despues)
        self.assertIn('tus puntos volvieron a tu saldo', despues)
        self.assertNotIn('/cancelar"', despues)
        self.assertIn('Tus premios anteriores', cancelado.text)

    def test_el_ticket_de_un_premio_entregado_o_vencido(self):
        self.entrar()
        self.post('/socios/canjear', premio_id=self.barato.id, volver='premios')
        canje = self.canjes()
        canje.sudo()._entregar('prueba')
        entregado = self.url_open(f'/socios/canjes/{canje.codigo}').text
        self.assertIn('Ya lo usaste', entregado)
        self.assertNotIn('/cancelar"', entregado)
        self.asentar(self.socia, 'ajuste', 500)   # con los 700 que le quedaban no le alcanzaba para el de 900
        self.post('/socios/canjear', premio_id=self.medio.id, volver='premios')
        otro = self.canjes() - canje
        self.assertEqual(len(otro), 1)
        otro.sudo()._cerrar('vencido', 'Venció el código sin pasar por la tienda. Te devolvimos los puntos.', 'sistema')
        self.assertIn('Venció', self.url_open(f'/socios/canjes/{otro.codigo}').text)
