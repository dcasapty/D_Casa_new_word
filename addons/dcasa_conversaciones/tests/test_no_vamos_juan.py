"""Juan y «A dónde no vamos» (la persona dueña, 2026-12-30: «para que Juan diga no, allá no vamos, lo siento, pero con
mucha educación»). Lugares y precios del fixture de dcasa_envios (inventados)."""
import json

from odoo.tests import tagged

from .test_envios_juan import EnviosJuanCase


@tagged('post_install', '-at_install')
class TestNoVamosJuan(EnviosJuanCase):

    def poner(self, lugar, alcance='lugar'):
        return self.env['dcasa.envio.no.vamos'].with_user(self.gerencia).create(
            {'lugar_id': lugar.id, 'alcance': alcance})

    def revisar_el_no(self, datos, nombre):
        self.assertEqual(datos['estado'], 'no_vamos')
        frase = datos['frase_para_el_cliente']
        self.assertIn('Lo siento mucho', frase)
        self.assertIn(nombre, frase)
        self.assertIn('retires en nuestra tienda', frase, 'el no lleva una salida')
        self.assertNotIn('vendedora', frase, 'nadie lo va a confirmar')
        self.assertNotIn('$', json.dumps(datos), 'ningún precio')

    def test_dice_que_no_con_educacion_y_al_quitarlo_vuelve_el_precio(self):
        regla = self.poner(self.costa)
        self.revisar_el_no(self.envio(lugar='Costa Inventada'), 'Costa Inventada')
        self.revisar_el_no(self.envio(lugar_id=self.costa.id), 'Costa Inventada')
        regla.active = False
        self.assertEqual(self.envio(lugar='Costa Inventada')['estado'], 'precio')

    def test_si_escribe_el_nombre_de_la_zona(self):
        self.assertNotEqual(self.envio(lugar='Colón').get('estado'), 'no_vamos')
        self.poner(self.colon, 'provincia')
        for texto in ('Colón', 'colon', 'provincia de Colón'):
            with self.subTest(texto=texto):
                self.revisar_el_no(self.envio(lugar=texto), 'Colón')

    def test_un_lugar_con_el_mismo_nombre_a_donde_si_vamos_no_se_niega(self):
        self.env['dcasa.envio.lugar'].with_user(self.gerencia).create(
            {'name': 'Colón', 'dist': 'La Chorrera', 'tipo': 'barrio', 'km': 3})
        self.poner(self.colon, 'provincia')
        self.assertNotEqual(self.envio(lugar='Colón')['estado'], 'no_vamos')

    def test_varios_lugares_y_a_ninguno_vamos_no_pregunta_cual(self):
        Lugar = self.env['dcasa.envio.lugar'].with_user(self.gerencia)
        dos = [Lugar.create({'name': 'Loma Repetida', 'dist': dist, 'prov': 'Panamá', 'tipo': 'barrio', 'km': 40})
               for dist in ('Chepo', 'Panamá')]
        self.poner(dos[0])
        self.assertNotEqual(self.envio(lugar='Loma Repetida')['estado'], 'no_vamos', 'a la otra sí vamos')
        self.poner(dos[1])
        self.revisar_el_no(self.envio(lugar='Loma Repetida'), 'esa zona')

    def test_no_lo_suma_aunque_antes_le_dio_el_precio(self):
        self.cotizar({'codigo': 'ZZ-SOFA'})
        self.envio(lugar_id=self.costa.id)
        self.poner(self.costa)
        datos = self.agregar(self.costa)
        self.assertFalse(datos['sumado'])
        self.revisar_el_no(datos, 'Costa Inventada')
