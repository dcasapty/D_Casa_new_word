"""Las reglas puras de la Zona de Ataque: sin base de datos."""
from odoo.addons.dcasa_zona_ataque.models import reglas as R
from odoo.tests import BaseCase, tagged


@tagged('post_install', '-at_install')
class TestReglasDeLaZona(BaseCase):

    # --- las señales de intención de compra ---------------------------------------------------------

    def test_normalizar_quita_tildes_mayusculas_y_signos(self):
        self.assertEqual(R.normalizar('¿Cuánto CUESTA   la cama?'), 'cuanto cuesta la cama')
        self.assertEqual(R.normalizar(None), '')

    def test_las_cuatro_senales_de_la_duena_y_sus_palabras(self):
        casos = {
            'precio': '¿Cuánto cuesta la cama queen?', 'entrega': 'Hacen envíos a Arraiján?',
            'detalle': 'Me mandas fotos y las medidas', 'fecha': 'La quiero para el 15 de enero',
        }
        for clave, texto in casos.items():
            self.assertIn(clave, [c for c, _t in R.senales_en([texto])], f'{clave}: {texto}')

    def test_sin_senales_en_un_saludo_ni_en_un_agradecimiento(self):
        self.assertEqual(R.senales_en(['Hola buenas tardes', 'Gracias', 'ok']), [])
        self.assertEqual(R.senales_en([]), [])
        self.assertEqual(R.senales_en([None, '']), [])

    def test_una_palabra_suelta_no_es_parte_de_otra(self):
        # «precio» no está dentro de «aprecio», ni «foto» dentro de «fotografía» sin que lo diga
        self.assertEqual(R.senales_en(['te tengo mucho aprecio']), [])

    def test_las_senales_que_agrega_la_duena_se_suman(self):
        self.assertEqual(R.senales_en(['¿Aceptan tarjeta?']), [])
        extra = 'aceptan tarjeta\ncuántas cuotas'
        self.assertEqual([c for c, _t in R.senales_en(['¿Aceptan tarjeta?'], extra)], ['otras'])
        self.assertEqual([c for c, _t in R.senales_en(['Cuantas cuotas serían'], extra)], ['otras'])

    def test_una_expresion_mal_escrita_no_tumba_nada(self):
        self.assertTrue(R.senales_de_intencion())   # las de za.json cargan

    def test_anuncios_por_el_nombre_de_la_campana(self):
        self.assertTrue(R.es_de_anuncios('Campaña Navidad', None, None))
        self.assertTrue(R.es_de_anuncios(None, 'Facebook Ads', None))
        self.assertFalse(R.es_de_anuncios(None, 'WhatsApp', 'Chat'))
        self.assertFalse(R.es_de_anuncios(None, None, None))

    # --- a quién pasa Sofía ------------------------------------------------------------------------

    def decidir(self, **cambios):
        base = dict(ventana_abierta=False, tiene_apartado=False, tiene_cotizacion=False, temperatura='3',
                    de_anuncios=False, senales=[], vendedora_atiende=False, dias_sin_escribir_la_vendedora=None,
                    dias_para_pasar=0)
        base.update(cambios)
        return R.decidir_pase(**base)

    def test_con_la_ventana_abierta_todavia_no(self):
        self.assertEqual(self.decidir(ventana_abierta=True)[0], R.ESPERAR)

    def test_pasa_con_apartado_cotizacion_o_si_pregunto_y_no_cerro(self):
        self.assertEqual(self.decidir(tiene_apartado=True)[:2], (R.PASAR, 'apartado'))
        self.assertEqual(self.decidir(tiene_cotizacion=True)[:2], (R.PASAR, 'cotizacion'))
        self.assertEqual(self.decidir(temperatura='2')[:2], (R.PASAR, 'caliente'))
        self.assertEqual(self.decidir(temperatura='3')[:2], (R.PASAR, 'caliente'))

    def test_nunca_mientras_una_vendedora_lo_atiende(self):
        self.assertEqual(self.decidir(vendedora_atiende=True, dias_sin_escribir_la_vendedora=30)[0], R.ESPERAR,
                         'sin el ajuste de días, nunca mientras la vendedora lo tenga')

    def test_si_la_vendedora_lleva_mas_dias_de_los_del_ajuste_sin_escribir_si(self):
        atiende = {'vendedora_atiende': True, 'dias_para_pasar': 3}
        self.assertEqual(self.decidir(dias_sin_escribir_la_vendedora=2, **atiende)[0], R.ESPERAR)
        self.assertEqual(self.decidir(dias_sin_escribir_la_vendedora=3, **atiende)[0], R.PASAR)
        self.assertEqual(self.decidir(dias_sin_escribir_la_vendedora=None, **atiende)[0], R.PASAR,
                         'si nunca le escribió y el ajuste está puesto, pasa')

    def test_un_frio_o_de_anuncios_solo_entra_con_intencion(self):
        senal = [('precio', 'Pidió precio o cotización')]
        for temperatura in ('1', None):
            self.assertEqual(self.decidir(temperatura=temperatura)[0], R.DESCARTAR)
            self.assertEqual(self.decidir(temperatura=temperatura, senales=senal)[:2], (R.PASAR, 'intencion'))
        self.assertEqual(self.decidir(temperatura='3', de_anuncios=True)[0], R.DESCARTAR, 'de anuncios sin intención')
        self.assertEqual(self.decidir(temperatura='3', de_anuncios=True, senales=senal)[:2], (R.PASAR, 'intencion'))
        decision, _motivo, por_que = self.decidir(temperatura='1')
        self.assertIn('intención de compra', por_que)

    def test_un_frio_con_cotizacion_o_apartado_entra_aunque_no_pregunte(self):
        self.assertEqual(self.decidir(temperatura='1', tiene_cotizacion=True)[:2], (R.PASAR, 'cotizacion'))
        self.assertEqual(self.decidir(temperatura='1', tiene_apartado=True)[:2], (R.PASAR, 'apartado'))

    # --- el orden de la cola -------------------------------------------------------------------------

    def test_la_puntuacion_mezcla_valor_cantidad_e_interes(self):
        filas = [{'id': 1, 'valor': 1000.0, 'cantidad': 2, 'temperatura': '1'},
                 {'id': 2, 'valor': 100.0, 'cantidad': 1, 'temperatura': '3'},
                 {'id': 3, 'valor': 0.0, 'cantidad': 0, 'temperatura': '3'}]
        puntos = R.puntuaciones(filas)
        self.assertGreater(puntos[1], puntos[3], 'el valor cuenta')
        self.assertGreater(puntos[2], puntos[3], 'lo cotizado, aunque poco, le gana a nada')
        self.assertAlmostEqual(puntos[1], 1.0 + 1 / 3, places=3)
        self.assertAlmostEqual(puntos[3], 1.0, places=3, msg='sin valor: solo el interés (caliente = 1)')

    def test_los_pesos_cambian_el_orden(self):
        filas = [{'id': 1, 'valor': 1000.0, 'cantidad': 1, 'temperatura': '1'},
                 {'id': 2, 'valor': 10.0, 'cantidad': 1, 'temperatura': '3'}]
        solo_valor = R.puntuaciones(filas, peso_valor=1.0, peso_interes=0.0)
        solo_interes = R.puntuaciones(filas, peso_valor=0.0, peso_interes=1.0)
        self.assertGreater(solo_valor[1], solo_valor[2])
        self.assertGreater(solo_interes[2], solo_interes[1])
        self.assertEqual(R.puntuaciones([]), {})

    def test_pesos_validos(self):
        self.assertTrue(R.pesos_validos(1.0, 1.0))
        self.assertTrue(R.pesos_validos(0.0, 2.0))
        self.assertFalse(R.pesos_validos(0.0, 0.0))
        self.assertFalse(R.pesos_validos(-1.0, 1.0))

    # --- la firma y el celular ----------------------------------------------------------------------

    def test_la_firma_es_el_primer_nombre_de_la_vendedora_o_el_equipo(self):
        self.assertEqual(R.firma('Hillary Gómez', "el equipo de D'CASA"), 'Hillary')
        self.assertEqual(R.firma('', "el equipo de D'CASA"), "el equipo de D'CASA")
        self.assertEqual(R.firma(None, "el equipo de D'CASA"), "el equipo de D'CASA")

    def test_mascara_de_celular(self):
        self.assertEqual(R.mascara_de_celular('+507 6026-1919'), '••••1919')
        self.assertEqual(R.mascara_de_celular(''), '')
        self.assertEqual(R.mascara_de_celular('12'), '••••')

    def test_no_hay_cifras_de_negocio_en_el_json_de_fabrica(self):
        """Ni porcentajes, ni descuentos, ni comisiones, ni topes: esas cifras las pone la dueña en Ajustes."""
        datos = R.cargar_za()
        self.assertEqual(datos['seguimientos'], 2, 'los 2 seguimientos son una decisión de la dueña')

        def claves(valor):
            if isinstance(valor, dict):
                for clave, hijo in valor.items():
                    yield clave
                    yield from claves(hijo)
            elif isinstance(valor, list):
                for hijo in valor:
                    yield from claves(hijo)
        for clave in claves({k: v for k, v in datos.items() if not k.startswith('$')}):
            for prohibida in ('pct', 'porcentaje', 'comision', 'descuento', 'tope', 'bono', 'monto'):
                self.assertNotIn(prohibida, clave.lower(), f'«{clave}» parece una cifra de negocio')
