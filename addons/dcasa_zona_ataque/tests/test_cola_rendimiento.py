"""Que la cola de la Zona no se ponga más lenta con más casos (auditoría de rendimiento, 2026-12-11).

La pantalla de la Zona vuelve a pedir ``za_cola`` cada 20 segundos, con el servidor en un solo proceso: lo que cueste
cada vuelta se le quita a todo lo demás. Dos cosas lo hacían crecer con los casos y quedan vigiladas aquí:

* la firma por usuario preguntaba por los usuarios de la Zona, por sus grupos y por los Ajustes en CADA fila (unas 6
  consultas de más por caso: una página de 100 casos pasaba de ~250 a ~870 consultas);
* emparejar cotizaciones con casos recorría todas las cotizaciones por cada caso (casos × cotizaciones, cuatro veces por
  vuelta): con 2,000 casos la vuelta tardaba unos 6 segundos de procesador.
"""
import random
from datetime import timedelta

from freezegun import freeze_time

from odoo import fields
from odoo.addons.dcasa_conversaciones.models import crm_reglas as CRM
from odoo.tests import tagged

from .common import AHORA, ZaCase

FILAS_DE_MAS = 8
# Lo que la firma por usuario puede sumar a la cola por cada caso de más: nada (se busca una vez por página). Antes
# sumaba unas 6 consultas por caso: los usuarios de la Zona, sus grupos y los Ajustes, en cada fila.
CONSULTAS_DE_MAS_POR_FILA = 0.5


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestLaColaNoCrecePorFila(ZaCase):
    FIRMA_POR_USUARIO = True   # justo lo que hacía consultas de más por fila

    def abrir(self, n, persona=None):
        partner, conv, lead = self.cliente(f'Rendimiento {n:02d}', f'6100{n:04d}', temperatura=CRM.CALIENTE, horas=30)
        return self.pasar(partner, conv, lead, persona=persona or self.persona)

    def consultas_de_la_cola(self, limite, usuario=None, **ajustes):
        Caso = self.Caso.with_user(usuario or self.admin)
        self.za.with_context(tracking_disable=True).write(ajustes)
        self.env.flush_all()
        self.env.invalidate_all()
        antes = self.env.cr.sql_log_count
        respuesta = Caso.za_cola(filtro='todos', limite=limite)
        return self.env.cr.sql_log_count - antes, respuesta

    def test_la_firma_por_usuario_no_suma_consultas_por_fila(self):
        """Con la firma por usuario encendida la cola cuesta lo mismo por fila que con ella apagada (lo que sume es
        fijo, no por caso). Lo demás que crece con las filas (el estado de contacto de cada cliente) viene de antes."""
        casos = [self.abrir(n, persona=self.persona if n % 2 else self.persona2) for n in range(2 + FILAS_DE_MAS)]
        self.consultas_de_la_cola(2)   # cachés de permisos y de vistas: se llenan una vez

        def de_mas(filas):
            con, __ = self.consultas_de_la_cola(filas, firma_por_usuario=True)
            sin, __ = self.consultas_de_la_cola(filas, firma_por_usuario=False)
            return con - sin
        pocas, muchas = de_mas(2), de_mas(len(casos))
        self.assertLessEqual(
            muchas - pocas, FILAS_DE_MAS * CONSULTAS_DE_MAS_POR_FILA,
            f'la firma suma {pocas} consultas con 2 filas y {muchas} con {len(casos)}: se busca una vez por caso')

    def test_la_cola_devuelve_todas_las_filas_pedidas(self):
        casos = [self.abrir(n) for n in range(2 + FILAS_DE_MAS)]
        __, respuesta = self.consultas_de_la_cola(len(casos))
        self.assertEqual(sorted(f['id'] for f in respuesta['casos']), sorted(c.id for c in casos))

    def test_la_firma_de_cada_fila_es_la_de_su_persona(self):
        """El lote de la página no cambia lo que dice cada fila: firma cada caso la persona a quien le tocó. (Gerencia
        mira: quien mira una persona de la Zona firmaría ella, porque al escribir toma el turno.)"""
        uno, dos = self.abrir(1, persona=self.persona), self.abrir(2, persona=self.persona2)
        filas = {f['id']: f for f in self.Caso.with_user(self.admin).za_cola(filtro='todos')['casos']}
        self.assertEqual((filas[uno.id]['firma'], filas[dos.id]['firma']), ('Pamela', 'Pilar'))
        self.assertEqual((filas[uno.id]['firma'], filas[dos.id]['firma']), (uno.firma, dos.firma))
        # y quien mira, si es de la Zona y nadie lo tiene tomado, firmaría él
        propias = {f['id']: f for f in self.Caso.with_user(self.persona2).za_cola(filtro='todos')['casos']}
        self.assertEqual((propias[uno.id]['firma'], propias[dos.id]['firma']), ('Pilar', 'Pilar'))

    def test_el_agente_de_ia_firma_con_su_nombre_de_pila_en_la_lista(self):
        """Quien no es una de las personas de la Zona (es un agente) firma sin lo que va después del guion."""
        agente = self.agente
        agente.name = 'Hillary-Hark'
        caso = self.abrir(3, persona=self.persona)
        caso.sudo().write({'reclamado_por': agente.id,
                           'reclamado_hasta': fields.Datetime.now() + timedelta(minutes=15)})
        fila = next(f for f in self.Caso.with_user(self.persona).za_cola(filtro='todos')['casos'] if f['id'] == caso.id)
        self.assertEqual(fila['firma'], 'Hillary')


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestEmparejarCotizacionesConCasos(ZaCase):
    """``_primera_orden_de_cada_caso`` da lo mismo que el recorrido de antes (cada caso, todas las órdenes)."""

    @staticmethod
    def de_siempre(casos, ordenes):
        salida = {}
        for caso in casos:
            partner = caso.partner_id.commercial_partner_id
            for orden in ordenes:
                if (caso.lead_id and orden.opportunity_id == caso.lead_id) \
                        or orden.partner_id.commercial_partner_id == partner:
                    salida[caso.id] = orden
                    break
        return salida

    def test_da_lo_mismo_que_el_recorrido_de_antes(self):
        azar = random.Random(7)
        clientes = [self.cliente_de_la_zona(f'Empareja {n}', f'6101{n:04d}')[:3] for n in range(6)]
        casos = self.Caso.browse([self.caso_de(partner).id for partner, __, __ in clientes])
        # una empresa con un contacto: la cotización del contacto es de la ficha comercial de la empresa
        hijo = self.env['res.partner'].create({'name': 'Contacto de Empareja 0', 'parent_id': clientes[0][0].id})
        ordenes = self.env['sale.order']
        for __ in range(14):
            partner, __, lead = azar.choice(clientes)
            otro_lead = azar.choice(clientes)[2]
            dueno = hijo if azar.random() < .25 else partner
            ordenes |= self.cotizacion(dueno, otro_lead if azar.random() < .4 else lead)
        # una cotización suelta de un cliente que no tiene caso: no es de nadie
        ordenes |= self.cotizacion(self.cliente('Sin caso', '61019999')[0], self.env['crm.lead'])
        # en el orden en que las busca la cola (la más nueva primero) y en otro (como los apartados)
        for orden in (ordenes.sorted('id', reverse=True), ordenes.sorted('id')):
            esperado = self.de_siempre(casos, orden)
            self.assertEqual(casos._primera_orden_de_cada_caso(orden), esperado)
            self.assertTrue(esperado, 'la prueba empareja algo')

    def test_sin_ordenes_no_empareja_nada(self):
        caso = self.cliente_de_la_zona('Sin ordenes', '61019001')[3]
        self.assertEqual(caso._primera_orden_de_cada_caso(self.env['sale.order']), {})
