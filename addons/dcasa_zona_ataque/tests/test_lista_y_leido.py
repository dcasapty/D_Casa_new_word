"""La lista aprobada el 2026-12-22: el último mensaje de quien sea, cuántos no ha leído quien mira, quién atiende, y que
la página no pregunte nada fila por fila."""
from datetime import timedelta

from freezegun import freeze_time

from odoo import fields
from odoo.exceptions import AccessError
from odoo.tests import tagged

from .common import AHORA
from .test_frenos_envio import SALUDO, FrenosCase, texto_n


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestLaListaDeLaZona(FrenosCase):

    def fila(self, caso, usuario=None):
        self.env.invalidate_all()
        return next(f for f in self.Caso.with_user(usuario or self.persona).za_cola()['casos'] if f['id'] == caso.id)

    def test_el_ultimo_mensaje_es_de_quien_lo_escribio(self):
        _p, _c, _l, caso, chat = self.conversando('Lista Quien', '61016001')
        fila = self.fila(caso)
        self.assertEqual((fila['ultimo_mensaje']['de'], fila['ultimo_mensaje']['autor']), ('', 'cliente'))
        self.Caso.with_user(self.persona).za_enviar(caso.id, texto_n(2))
        fila = self.fila(caso)
        self.assertEqual((fila['ultimo_mensaje']['de'], fila['sin_leer']), ('Tú', 0))
        self.assertTrue(texto_n(2).startswith(fila['ultimo_mensaje']['texto'].rstrip('…')))
        self.assertEqual(self.fila(caso, self.persona2)['ultimo_mensaje']['de'], self.persona.name.split(' ')[0])
        self.saliente(chat, autor='bot', texto='La cama queen viene con base')
        ultimo = self.fila(caso)['ultimo_mensaje']
        self.assertEqual((ultimo['de'], ultimo['texto']), ('Asistente', 'La cama queen viene con base'))
        # «contestó hace…» (el orden y el globo) sigue contando solo lo del cliente
        self.assertEqual(self.fila(caso)['ultimo_del_cliente'], 'Sí, me interesa')

    def test_sin_leer_cuenta_desde_lo_ultimo_nuestro_y_se_quita_al_abrirlo_solo_para_quien_lo_abrio(self):
        _p, _c, _l, caso, chat = self.conversando('Lista Sin Leer', '61016002')
        self.Caso.with_user(self.persona).za_enviar(caso.id, texto_n(2))
        self.del_cliente(chat, 'Hola')
        self.del_cliente(chat, '¿Entregan en Chorrera?')
        fila = self.fila(caso)
        self.assertEqual((fila['sin_leer'], fila['ultimo_mensaje']['texto']), (2, '¿Entregan en Chorrera?'))
        self.assertTrue(fila['espera_respuesta'])
        self.assertEqual(self.Caso.with_user(self.persona).za_marcar_leido(caso.id)['sin_leer'], 0)
        fila = self.fila(caso)
        self.assertEqual(fila['sin_leer'], 0)
        self.assertTrue(fila['espera_respuesta'], 'leerlo no es contestarle: sigue esperando')
        self.assertEqual(self.fila(caso, self.persona2)['sin_leer'], 2, 'cada quien lee lo suyo')
        self.del_cliente(chat, '¿Sigues ahí?')
        self.assertEqual(self.fila(caso)['sin_leer'], 1)
        self.assertEqual(self.Caso.with_user(self.persona).za_tarjeta(caso.id)['sin_leer'], 1)

    def test_lo_que_no_salio_o_esta_programado_no_es_el_ultimo_mensaje(self):
        _p, _c, _l, caso, _chat = self.conversando('Lista Programado', '61016003')
        antes = self.fila(caso)['ultimo_mensaje']
        self.programar(caso)
        r = self.Caso.with_user(self.persona).za_enviar(caso.id, texto_n(3))
        self.env.cr.execute("UPDATE dcasa_mensaje SET estado_envio = 'fallido' WHERE id = %s", [r['mensaje']['id']])
        fila = self.fila(caso)
        self.assertEqual(fila['ultimo_mensaje'], antes)
        self.assertGreaterEqual(fila['sin_leer'], 1, 'el cliente sigue sin respuesta')

    def test_quien_atiende(self):
        _p, conv, _l, caso = self.cliente_de_la_zona('Lista Atiende', '61016004')
        conv.sudo().write({'estado': 'bot'})
        self.assertEqual(self.fila(caso)['atiende_por']['tipo'], 'asistente')
        self.Caso.with_user(self.persona).za_tomar(caso.id)
        self.assertEqual(self.fila(caso, self.persona2)['atiende_por'],
                         {'tipo': 'persona', 'id': self.persona.id, 'nombre': self.persona.name})
        # Venció el turno, pero el chat sigue a su nombre
        caso.sudo().write({'reclamado_hasta': fields.Datetime.now() - timedelta(minutes=1)})
        self.assertEqual(self.fila(caso)['atiende_por']['id'], self.persona.id)
        self.Caso.with_user(self.persona).za_devolver_al_asistente(caso.id)
        self.assertEqual(self.fila(caso)['atiende_por']['tipo'], 'asistente')

    def test_la_vendedora_del_chat_congelado_no_sale_como_quien_atiende(self):
        _p, conv, _l, caso = self.cliente_de_la_zona('Lista Congelado', '61016005')
        conv.sudo().write({'estado': 'humano', 'asignada_a': self.vendedora.id, 'pausada_hasta': False})
        self.assertNotEqual(self.fila(caso)['atiende_por']['id'], self.vendedora.id)

    def test_marcar_leido_es_de_las_personas_de_la_zona(self):
        _p, _c, _l, caso, _chat = self.conversando('Lista Permiso', '61016006')
        for usuario in (self.vendedora, self.agente):
            with self.assertRaises(AccessError):
                self.Caso.with_user(usuario).za_marcar_leido(caso.id)

    def test_lo_de_la_lista_cuesta_lo_mismo_con_dos_filas_que_con_doce(self):
        casos = self.Caso
        for n in range(12):
            _p, _c, _l, caso = self.cliente_de_la_zona(f'Lista Costo {n:02d}', f'610170{n:02d}')
            if n % 2:
                self.Caso.with_user(self.persona).za_enviar(caso.id, SALUDO)
            casos |= caso

        def cuesta(algunos):
            self.env.flush_all()
            self.env.invalidate_all()
            antes = self.env.cr.sql_log_count
            algunos.with_user(self.persona)._za_poner_lo_de_la_lista([{'id': c} for c in algunos.ids], self.persona)
            return self.env.cr.sql_log_count - antes
        cuesta(casos)
        self.assertLessEqual(cuesta(casos) - cuesta(casos[:2]), 1)
