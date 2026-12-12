"""Con más de 10,000 contactos (12,000 sintéticos) la limpieza y las olas no se ponen lentas (2026-12-12).

Lo que se prueba es que las consultas NO crecen con el número de contactos: recalcular los grupos, el tablero, la
lista de
posibles repetidos y preparar una ola son un puñado de sentencias SQL de conjunto, no un bucle por ficha. El conteo
de consultas
y el tiempo quedan en el registro (``RENDIMIENTO``); la prueba solo falla por el conteo, que no depende de la
máquina."""
import logging
import time

from odoo.tests import tagged

from .test_contactos_grupos import ContactosCase

_logger = logging.getLogger(__name__)

SINTETICAS = 12000


@tagged('post_install', '-at_install')
class TestContactosConDoceMil(ContactosCase):

    def medir(self, etiqueta, funcion, maximo):
        """Corre ``funcion`` y falla si usó más de ``maximo`` consultas; anota el conteo y el tiempo."""
        self.env.flush_all()
        antes = self.env.cr.sql_log_count
        inicio = time.perf_counter()
        resultado = funcion()
        self.env.flush_all()
        consultas = self.env.cr.sql_log_count - antes
        _logger.info('RENDIMIENTO %s fichas sintéticas: %s -> %s consultas, %.3f s', SINTETICAS, etiqueta, consultas,
                     time.perf_counter() - inicio)
        self.assertLessEqual(consultas, maximo, f'{etiqueta}: {consultas} consultas (máximo {maximo})')
        return resultado

    def insertar_fichas(self):
        """12,000 fichas por SQL (rápido), con celular, algunas con correo, nombres repetidos y celulares repetidos."""
        self.env.cr.execute("""
            INSERT INTO res_partner (name, complete_name, active, is_company, type, phone,
                                     dcasa_telefono_llave, email, email_normalized, dcasa_nombre_llave,
                                     autopost_bills, group_rfq, group_on, create_date, write_date)
            SELECT n, n, true, (i %% 50 = 0), 'contact', t, 'pa:' || t,
                   CASE WHEN i %% 7 = 0 THEN 'sintetico' || i || '@ejemplo.com' END,
                   CASE WHEN i %% 7 = 0 THEN 'sintetico' || i || '@ejemplo.com' END,
                   'sintetico ' || (CASE WHEN i %% 100 = 2 THEN i - 1 ELSE i END)::text,
                   'ask', 'default', 'default', now(), now()
              FROM (SELECT i, 'Sintético ' || (CASE WHEN i %% 100 = 2 THEN i - 1 ELSE i END)::text AS n,
                           '7' || lpad((CASE WHEN i %% 500 = 0 THEN i - 1 ELSE i END)::text, 7, '0') AS t
                      FROM generate_series(1, %s) i) s
            RETURNING id
        """, [SINTETICAS])
        ids = [fila[0] for fila in self.env.cr.fetchall()]
        self.env.cr.execute('UPDATE res_partner SET commercial_partner_id = id WHERE id = ANY(%s)', [ids])
        self.env['res.partner'].invalidate_model()
        return ids

    def test_con_12000_fichas_las_consultas_no_crecen(self):
        Partner = self.env['res.partner']
        ids = self.insertar_fichas()
        fichas = Partner.browse(ids)
        # Lo que hicieron algunas de ellas (por el ORM, para que sean filas de verdad).
        for ficha in fichas[:40]:
            self.factura(ficha)
        self.env['sale.order'].create([{'partner_id': ficha.id} for ficha in fichas[100:220]])
        self.env['dcasa.conversacion'].create([
            {'canal': 'whatsapp_qr', 'id_externo': f'5079{i:07d}', 'partner_id': ficha.id}
            for i, ficha in enumerate(fichas[300:600])])
        self.env['crm.lead'].create([{'name': f'Interés {i}', 'partner_id': ficha.id}
                                     for i, ficha in enumerate(fichas[600:700])])

        primera = self.medir('recalcular los grupos (primera vez)', self.calcular, 12)
        self.assertGreaterEqual(primera['fichas'], SINTETICAS)
        self.assertGreaterEqual(primera['cambiadas'], SINTETICAS)
        segunda = self.medir('recalcular los grupos (sin cambios)', self.calcular, 12)
        self.assertEqual(segunda['cambiadas'], 0)

        Tablero = self.env['dcasa.contacto.tablero']
        filas = self.medir('tablero de grupos', lambda: Tablero.search([]), 3)
        por_grupo = {fila.grupo: fila for fila in filas}
        # 40 compras de aquí + las 5 de Cora, Carlos, Nico, Sara y la empresa; 300 chats + 100 oportunidades + Eva y
        # Lea.
        self.assertEqual(por_grupo['compro'].total, 40 + 5)
        self.assertEqual(por_grupo['escribio'].total, 300 + 100 + 2)
        self.assertGreaterEqual(por_grupo['total'].total, SINTETICAS)
        self.assertEqual(por_grupo['cotizo'].disponibles + por_grupo['compro'].disponibles
                         + por_grupo['escribio'].disponibles, por_grupo['total'].disponibles)

        # La lista de Contactos filtra y agrupa por lo guardado, sin calcular nada.
        self.medir('filtrar «Compró» en Contactos',
                   lambda: Partner.search_count([('dcasa_grupo_contacto', '=', 'compro')]), 2)
        self.medir('agrupar Contactos por grupo', lambda: Partner._read_group(
            [('dcasa_grupo_contacto', '!=', False)], ['dcasa_grupo_contacto'], ['__count']), 2)

        Duplicado = self.env['dcasa.contacto.duplicado']
        repetidos = self.medir('lista de posibles repetidos', lambda: Duplicado.search([]), 3)
        self.assertGreaterEqual(len(repetidos.filtered(lambda fila: fila.tipo == 'nombre')), SINTETICAS // 100)
        self.assertGreaterEqual(len(repetidos.filtered(lambda fila: fila.tipo == 'celular')), SINTETICAS // 500)

        asistente = self.env['dcasa.invitacion.ola.asistente'].create({'tamano': 1000})
        self.medir('lo que entraría a una ola', lambda: asistente.entrarian, 4)
        ola = self.medir('preparar una ola de 1,000', lambda: self.preparar(tamano=1000), 40)
        # Entran todos los disponibles (hay menos de 1,000): ninguna ola se pasa de lo que hay.
        self.assertEqual(ola.cantidad, por_grupo['total'].disponibles)
        self.assertEqual(ola.cantidad_compro, por_grupo['compro'].disponibles)
        self.assertEqual(ola.cantidad_cotizo, por_grupo['cotizo'].disponibles)
        self.assertEqual(ola.cantidad_escribio, por_grupo['escribio'].disponibles)
        self.medir('deshacer la ola', lambda: self._deshacer(ola), 12)
        self.assertFalse(Partner.search_count([('dcasa_ola_invitacion', '!=', False)]))
        # Una ola pequeña de verdad: 50 de 12,000.
        chica = self.medir('preparar una ola de 50', lambda: self.preparar(tamano=50), 40)
        self.assertEqual(chica.cantidad, 50)

    def _deshacer(self, ola):
        ola.motivo_deshacer = 'prueba de rendimiento'
        return ola.action_deshacer()
