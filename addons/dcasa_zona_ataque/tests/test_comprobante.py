"""Los comprobantes de pago de la Zona: la persona los manda a Caja, Caja los valida (registra el pago con «Pagar» de
siempre) o los rechaza con su motivo, el agente solo deja su propuesta y el adjunto sensible nunca llega a un agente."""
import base64
import io
import itertools
import json

from freezegun import freeze_time
from PIL import Image

from odoo import fields
from odoo.exceptions import AccessError, UserError
from odoo.tests import new_test_user, tagged

from ..models.comprobante import es_caja
from .common import AHORA
from .test_cierre_comun import CierreCase

SALUDO = "Buenos días, soy Hillary de D'CASA. ¿Pudiste ver la cama?"
TEXTO_PRIVADO = 'Mi cédula es 8-123-4567, ya pagué por Yappy'


_foto = itertools.count()


def jpeg_de_prueba():
    """Una foto distinta cada vez: la misma foto en dos comprobantes significa otra cosa (``pago_cobro.py``)."""
    imagen = io.BytesIO()
    Image.new('RGB', (50, 40 + next(_foto)), (10, 120, 200)).save(imagen, 'JPEG')
    return imagen.getvalue()


class ComprobanteCase(CierreCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Comprobante = cls.env['dcasa.za.comprobante']

    def del_cliente_con_comprobante(self, caso, texto=TEXTO_PRIVADO, nombre='comprobante.jpg'):
        """El cliente manda su comprobante por el chat del QR: un mensaje con una imagen."""
        adjunto = self.env['ir.attachment'].create({'name': nombre, 'raw': jpeg_de_prueba(), 'mimetype': 'image/jpeg'})
        return self.Mensaje.create({
            'conversacion_id': caso.conversacion_id.id, 'id_mensaje': f'wamid.cmp.{adjunto.id}',
            'direccion': 'entrante', 'autor': 'cliente', 'tipo': 'mensaje', 'texto': texto,
            'estado_envio': 'recibido', 'ts': fields.Datetime.now(), 'adjunto_ids': [(6, 0, adjunto.ids)]})

    def preparar(self, facturada=True, **kw):
        """Un caso con su venta confirmada (y su factura), el chat del QR abierto y el comprobante del cliente."""
        partner, conv, lead, caso = self.caso_de_persona(**kw)
        orden = self.confirmada(self.cotizada(caso))
        factura = self.facturada(orden) if facturada else self.env['account.move']
        self.za.za_enviar(caso.id, SALUDO)
        mensaje = self.del_cliente_con_comprobante(caso)
        return caso, orden, factura, mensaje

    def a_caja(self, caso, mensaje, orden, forma=None):
        datos = self.za.za_enviar_comprobante_a_caja(caso.id, mensaje.id, orden.id, forma)
        return self.Comprobante.browse(datos['comprobante']['id'])

    def valida_caja(self, comprobante, monto=None, usuario=None):
        usuario = usuario or self.caja
        accion = comprobante.with_user(usuario).action_validar()
        asistente = self.env['dcasa.za.comprobante.validar'].with_user(usuario).with_context(
            **accion['context']).create({'diario_id': self.diario.id, **({'monto': monto} if monto else {})})
        return asistente.action_confirmar()


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestMandarElComprobanteACaja(ComprobanteCase):

    def test_sin_decir_como_se_entrega_no_va_a_caja(self):
        """Plan pago → chofer (2026-12-18): sin envío ni «Retira en la tienda», Bodega la dejaría «Sin definir»."""
        metodo = self.env['dcasa.za.caso']._za_metodo_retiro()
        if not metodo:
            self.skipTest('Sin un método «Retiro en tienda» no se exige (la persona no tendría cómo escogerlo).')
        _partner, _conv, _lead, caso = self.caso_de_persona()
        orden = self.confirmada(self.cotizada(caso, retiro=False))
        self.za.za_enviar(caso.id, SALUDO)
        mensaje = self.del_cliente_con_comprobante(caso)
        with self.assertRaisesRegex(UserError, 'di cómo se entrega'):
            self.za.za_enviar_comprobante_a_caja(caso.id, mensaje.id, orden.id)
        self.assertFalse(self.Comprobante.search([('orden_id', '=', orden.id)]))
        orden.sudo().carrier_id = metodo
        self.assertTrue(self.a_caja(caso, mensaje, orden))

    def test_retira_en_la_tienda_desde_cerrar_venta(self):
        if not self.env['dcasa.za.caso']._za_metodo_retiro():
            self.skipTest('Sin un método «Retiro en tienda» no hay botón que probar.')
        _partner, _conv, _lead, caso = self.caso_de_persona()
        orden = self.cotizada(caso, retiro=False)
        datos = self.por_el_mcp(self.persona).za_cotizar(caso.id, self.lineas(self.cama), envio={'retiro': True},
                                                         orden_id=orden.id)
        self.assertTrue(datos['retiro'])
        self.assertEqual(datos['envio']['estado'], 'retiro')
        self.assertFalse(self.env['dcasa.za.caso']._za_falta_como_se_entrega(orden))

    def test_la_persona_lo_manda_a_caja_y_marca_el_pago_de_la_zona(self):
        caso, orden, factura, mensaje = self.preparar()
        antes = self.env['dcasa.za.caso'].browse(caso.id).etapa
        resultado = self.za.za_enviar_comprobante_a_caja(caso.id, mensaje.id, orden.id, 'yappy')
        self.assertFalse(resultado['ya_estaba'])
        fila = resultado['comprobante']
        self.assertEqual((fila['estado'], fila['forma'], fila['orden']['numero']), ('pendiente', 'yappy', orden.name))
        self.assertEqual(fila['monto_esperado'], factura.amount_residual, 'lo que falta por cobrar de la factura')
        self.assertEqual(fila['factura']['numero'], factura.name)
        comprobante = self.Comprobante.browse(fila['id'])
        self.assertEqual((comprobante.caso_id, comprobante.enviado_por), (caso, self.persona))
        self.assertEqual(orden.dcasa_za_caso_id, caso, 'el pedido queda marcado como pago de la Zona')
        self.assertEqual(comprobante.adjunto_ids, mensaje.adjunto_ids)
        self.assertEqual(self.env['dcasa.za.caso'].browse(caso.id).etapa, antes, 'mandarlo no cierra nada')

    def test_sin_factura_todavia_el_monto_esperado_es_el_total_del_pedido(self):
        caso, orden, _f, mensaje = self.preparar(facturada=False)
        comprobante = self.a_caja(caso, mensaje, orden)
        self.assertEqual((comprobante.monto_esperado, comprobante.factura_id),
                         (orden.amount_total, self.env['account.move']))

    def test_el_adjunto_queda_sensible_y_el_agente_no_lo_ve_ni_su_texto(self):
        caso, orden, _f, mensaje = self.preparar()
        self.a_caja(caso, mensaje, orden)
        self.assertTrue(mensaje.adjunto_ids.dcasa_sensible)
        self.assertTrue(mensaje.tiene_sensible)
        visto = self.Caso.with_user(self.agente).za_mensajes(caso.id)['qr']['mensajes'][-1]
        self.assertEqual((visto['texto'], visto['sensible'], visto['adjuntos']), ('', True, []))
        visto_persona = self.Caso.with_user(self.persona).za_mensajes(caso.id)['qr']['mensajes'][-1]
        self.assertEqual(visto_persona['texto'], TEXTO_PRIVADO, 'la persona lo ve en el chat como siempre')

    def test_nada_del_comprobante_va_a_un_agente_ni_al_libro(self):
        caso, orden, _f, mensaje = self.preparar()
        comprobante = self.a_caja(caso, mensaje, orden)
        self.por_el_mcp(self.agente).za_proponer_comprobante(comprobante.id, False, 'El monto no coincide')
        for datos in (self.Caso.with_user(self.agente).za_comprobantes('todos'),
                      self.por_el_mcp(self.agente).za_proponer_comprobante(comprobante.id, True, 'Ahora sí'),
                      self.Caso.with_user(self.persona).za_comprobantes('todos'), comprobante._como_dict()):
            texto = json.dumps(datos, default=str)
            for secreto in ('comprobante.jpg', 'cédula', '8-123', 'adjunto', 'imagen', 'raw'):
                self.assertNotIn(secreto, texto, f'«{secreto}» no va en lo que se devuelve')
        libro = json.dumps([[e.detalle, e.datos] for e in self.eventos(caso)], default=str)
        self.assertNotIn('8-123', libro)
        self.assertNotIn('comprobante.jpg', libro)
        for usuario in (self.agente, self.persona, self.vendedora):
            with self.assertRaises(AccessError, msg=usuario.name):
                self.Comprobante.with_user(usuario).search([])

    def test_un_mismo_comprobante_no_se_manda_dos_veces(self):
        caso, orden, _f, mensaje = self.preparar()
        primero = self.a_caja(caso, mensaje, orden)
        otra = self.za.za_enviar_comprobante_a_caja(caso.id, mensaje.id, orden.id)
        self.assertTrue(otra['ya_estaba'])
        self.assertEqual(otra['comprobante']['id'], primero.id)
        self.assertEqual(self.Comprobante.search_count([('mensaje_id', '=', mensaje.id)]), 1)

    def test_solo_un_mensaje_del_cliente_de_ese_caso_con_archivo_y_un_pedido_suyo(self):
        caso, orden, _f, mensaje = self.preparar()
        sin_archivo = self.del_cliente(caso.conversacion_id, 'ya pagué', minutos=3)[1]
        nuestro = self.mensajes_de(caso.conversacion_id)[0]
        otro_caso, otra_orden, _f2, otro_mensaje = self.preparar(nombre='Otra Cliente', celular='61010020')
        malos = ((sin_archivo.id, orden.id), (nuestro.id, orden.id), (otro_mensaje.id, orden.id),
                 (mensaje.id, otra_orden.id), (999999999, orden.id), (mensaje.id, 999999999), (True, orden.id),
                 (mensaje.id, True))
        for mensaje_id, orden_id in malos:
            with self.assertRaises(UserError, msg=repr((mensaje_id, orden_id))):
                self.za.za_enviar_comprobante_a_caja(caso.id, mensaje_id, orden_id)
        with self.assertRaisesRegex(UserError, 'forma'):
            self.za.za_enviar_comprobante_a_caja(caso.id, mensaje.id, orden.id, 'cheque')
        self.assertFalse(self.Comprobante.search_count([]))

    def test_avisa_a_caja_por_telegram_con_lo_minimo(self):
        enviados = self.telegram(self.caja, self.persona)
        caso, orden, _f, mensaje = self.preparar()
        self.a_caja(caso, mensaje, orden)
        avisos = [texto for chat, texto in enviados if 'Comprobante por validar' in texto]
        self.assertEqual(len(avisos), 1, 'solo a Caja: la persona no recibe este aviso')
        self.assertIn(orden.name, avisos[0])
        self.assertIn('Marta Cierre', avisos[0])
        for privado in ('comprobante.jpg', '8-123', 'cédula', 'Yappy'):
            self.assertNotIn(privado, avisos[0])

    def test_si_a_nadie_le_llega_el_telegram_queda_una_tarea_para_caja(self):
        caso, orden, _f, mensaje = self.preparar()
        self.a_caja(caso, mensaje, orden)
        tareas = orden.activity_ids.filtered(lambda a: 'Validar el comprobante' in a.summary)
        self.assertTrue(tareas)
        self.assertTrue(set(tareas.user_id.ids) <= set(self.env['res.users'].search(
            [('all_group_ids', 'in', self.env.ref('dcasa_base.group_caja').ids)]).ids))

    def test_quien_puede_mandarlo_a_caja(self):
        caso, orden, _f, mensaje = self.preparar()
        for usuario in (self.agente, self.vendedora, self.caja, self.interno):
            with self.assertRaises(AccessError, msg=usuario.name):
                self.Caso.with_user(usuario).za_enviar_comprobante_a_caja(caso.id, mensaje.id, orden.id)
        self.soltar(caso)
        self.assertTrue(self.Caso.with_user(self.gerente).za_enviar_comprobante_a_caja(
            caso.id, mensaje.id, orden.id)['comprobante']['id'])

    def test_el_candado_de_turno_y_un_caso_cerrado(self):
        caso, orden, _f, mensaje = self.preparar()
        self.za.za_tomar(caso.id)
        with self.assertRaisesRegex(UserError, 'Lo atiende'):
            self.Caso.with_user(self.persona2).za_enviar_comprobante_a_caja(caso.id, mensaje.id, orden.id)
        caso._terminar('perdido', motivo='otro')
        with self.assertRaisesRegex(UserError, 'cerrado'):
            self.za.za_enviar_comprobante_a_caja(caso.id, mensaje.id, orden.id)


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestSoloCajaValida(ComprobanteCase):

    def mandado(self):
        caso, orden, factura, mensaje = self.preparar()
        return caso, orden, factura, self.a_caja(caso, mensaje, orden)

    def test_la_persona_los_agentes_y_las_vendedoras_no_validan_ni_rechazan(self):
        _caso, _orden, factura, comprobante = self.mandado()
        for usuario in (self.persona, self.agente, self.vendedora, self.interno):
            for boton in ('action_validar', 'action_rechazar'):
                with self.assertRaises(AccessError, msg=f'{usuario.name} {boton}'):
                    getattr(comprobante.with_user(usuario), boton)()
            with self.assertRaises(AccessError, msg=usuario.name):
                self.env['dcasa.za.comprobante.validar'].with_user(usuario).with_context(
                    default_comprobante_id=comprobante.id).create({'diario_id': self.diario.id})
        self.assertEqual((comprobante.estado, factura.payment_state), ('pendiente', 'not_paid'))

    def perfiles_de_agente(self):
        """Los usuarios agente (``_brian_es_agente``) que pueden tener permisos de dinero: el de la Zona con Caja, el de
        la Zona con Gerencia, y el de Gerencia SIN el grupo «Agente de Zona» (solo el grupo de agente de Brian), que es
        el que antes se colaba como Caja."""
        grupos = {
            'za_agente_caja': 'base.group_user,dcasa_zona_ataque.group_za_agente,dcasa_base.group_caja',
            'za_agente_gerencia': 'base.group_user,dcasa_zona_ataque.group_za_agente,sales_team.group_sale_manager,'
                                  'dcasa_base.group_gerencia',
            'za_agente_brian_gerencia': 'base.group_user,dcasa_brian.group_agente_ia,sales_team.group_sale_manager,'
                                        'dcasa_base.group_gerencia',
            'za_agente_brian_contador': 'base.group_user,dcasa_brian.group_agente_ia,account.group_account_manager',
            'za_agente_brian_admin': 'base.group_user,dcasa_brian.group_agente_ia,base.group_system',
        }
        usuarios = [new_test_user(self.env, login=login, name=login, groups=lista) for login, lista in grupos.items()]
        for usuario in usuarios:
            self.assertTrue(usuario._brian_es_agente(), usuario.login)
        sin_za = usuarios[2]
        self.assertFalse(sin_za.has_group('dcasa_zona_ataque.group_za_agente'), 'el perfil que antes se colaba')
        self.assertTrue(sin_za._dcasa_puede_cobrar(), 'por sus grupos, el dinero sí le tocaría')
        return usuarios

    def test_ningun_usuario_agente_valida_ni_rechaza_tenga_los_grupos_que_tenga(self):
        _caso, _orden, factura, comprobante = self.mandado()
        for usuario in self.perfiles_de_agente():
            for boton in ('action_validar', 'action_rechazar'):
                with self.assertRaisesRegex(AccessError, 'Solo Caja', msg=f'{usuario.login} {boton}'):
                    getattr(comprobante.with_user(usuario), boton)()
            for asistente in ('dcasa.za.comprobante.validar', 'dcasa.za.comprobante.rechazar'):
                with self.assertRaises(AccessError, msg=f'{usuario.login} {asistente}'):
                    self.env[asistente].with_user(usuario).with_context(
                        default_comprobante_id=comprobante.id).default_get(['comprobante_id'])
            self.assertFalse(es_caja(usuario), usuario.login)
        comprobante.invalidate_recordset()
        self.assertEqual((comprobante.estado, factura.payment_state), ('pendiente', 'not_paid'))
        self.assertFalse(comprobante.pago_id)

    def test_un_asistente_ya_abierto_tampoco_lo_confirma_un_agente(self):
        """Aunque el asistente se hubiera creado con otro usuario, al confirmar se vuelve a mirar quién lo hace."""
        _caso, _orden, factura, comprobante = self.mandado()
        accion = comprobante.with_user(self.caja).action_validar()
        asistente = self.env['dcasa.za.comprobante.validar'].with_user(self.caja).with_context(
            **accion['context']).create({'diario_id': self.diario.id})
        for usuario in self.perfiles_de_agente():
            with self.assertRaises(AccessError, msg=usuario.login):
                asistente.with_user(usuario).action_confirmar()
        comprobante.invalidate_recordset()
        self.assertEqual((comprobante.estado, factura.payment_state), ('pendiente', 'not_paid'))

    def test_la_persona_de_caja_de_verdad_sigue_pudiendo_validar_y_rechazar(self):
        self.perfiles_de_agente()   # que existan al lado no cambia nada
        caso, orden, factura, mensaje = self.preparar()
        por_validar = self.a_caja(caso, mensaje, orden)
        for usuario in (self.caja, self.gerencia, self.admin):
            self.assertTrue(es_caja(usuario), usuario.name)
        self.valida_caja(por_validar)
        self.assertEqual((por_validar.estado, por_validar.resuelto_por), ('validado', self.caja))
        self.assertIn(factura.payment_state, ('paid', 'in_payment'))
        # y rechazar, con otro pedido
        caso2, orden2, _f2, mensaje2 = self.preparar(celular='61010088', nombre='Otra Marta')
        por_rechazar = self.a_caja(caso2, mensaje2, orden2)
        accion = por_rechazar.with_user(self.caja).action_rechazar()
        self.env['dcasa.za.comprobante.rechazar'].with_user(self.caja).with_context(
            **accion['context']).create({'motivo': 'No es de este pedido'}).action_confirmar()
        self.assertEqual((por_rechazar.estado, por_rechazar.resuelto_por), ('rechazado', self.caja))

    def test_nadie_edita_ni_borra_un_comprobante_a_mano(self):
        _caso, _orden, _factura, comprobante = self.mandado()
        for usuario in (self.caja, self.gerencia, self.gerente, self.persona):
            with self.assertRaises(AccessError, msg=usuario.name):
                comprobante.with_user(usuario).write({'estado': 'validado'})
            with self.assertRaises(AccessError, msg=usuario.name):
                comprobante.with_user(usuario).unlink()
        with self.assertRaises(UserError):
            comprobante.sudo().unlink()
        self.assertEqual(comprobante.estado, 'pendiente')

    def test_caja_ve_la_bandeja_con_la_imagen_y_los_demas_no(self):
        caso, _orden, _factura, comprobante = self.mandado()
        visto = self.Comprobante.with_user(self.caja).search([('id', '=', comprobante.id)])
        self.assertEqual(visto, comprobante)
        self.assertEqual(base64.b64decode(visto.imagen), comprobante.sudo().adjunto_ids[:1].raw)
        self.assertTrue(visto.archivo_nombre)
        with self.assertRaises(AccessError):
            comprobante.with_user(self.persona).read(['imagen'])
        for usuario in (self.vendedora, self.persona):
            with self.assertRaises(AccessError, msg=usuario.name):
                self.Comprobante.with_user(usuario).search([])

    def test_la_bandeja_tiene_su_menu_para_caja_gerencia_y_contabilidad(self):
        menu = self.env.ref('dcasa_zona_ataque.menu_za_comprobantes')
        for usuario, ve in ((self.caja, True), (self.gerencia, True), (self.vendedora, False), (self.persona, False)):
            visibles = self.env['ir.ui.menu'].with_user(usuario)._visible_menu_ids()
            self.assertEqual(menu.id in visibles, ve, usuario.name)


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestValidar(ComprobanteCase):

    def test_caja_valida_y_se_registra_el_pago_con_pagar_de_siempre(self):
        caso, orden, factura, mensaje = self.preparar()
        comprobante = self.a_caja(caso, mensaje, orden)
        total = factura.amount_total
        resultado = self.valida_caja(comprobante)
        self.assertEqual(resultado, {'type': 'ir.actions.act_window_close'})
        self.assertEqual((comprobante.estado, comprobante.resuelto_por, comprobante.monto_pagado),
                         ('validado', self.caja, total))
        self.assertTrue(comprobante.resuelto_en)
        self.assertEqual(comprobante.pago_id.amount, total)
        self.assertEqual(comprobante.pago_id.create_uid, self.caja, 'el pago lo registró Caja, no el sistema')
        self.assertIn(factura.payment_state, ('paid', 'in_payment'))
        self.assertTrue(orden.message_ids.filtered(lambda m: 'validó el comprobante' in (m.body or '')))
        self.assertTrue(self.eventos(caso, 'nota').filtered(lambda e: 'validó el comprobante' in e.detalle))

    def test_validar_cierra_la_venta_y_la_devuelve_al_panel(self):
        caso, orden, _f, mensaje = self.preparar()
        comprobante = self.a_caja(caso, mensaje, orden)
        self.valida_caja(comprobante)
        caso.invalidate_recordset()
        self.assertEqual(caso.etapa, 'cerrado')
        self.assertTrue(orden.dcasa_za_cerrada_en)
        self.assertTrue(caso.entrega_id)

    def test_el_primer_abono_menor_a_la_mitad_lo_frena_el_pago_de_siempre_y_gerencia_si_puede(self):
        caso, orden, factura, mensaje = self.preparar()
        comprobante = self.a_caja(caso, mensaje, orden)
        poco = round(factura.amount_total * 0.1, 2)
        with self.assertRaisesRegex(UserError, 'primer abono'):
            self.valida_caja(comprobante, monto=poco)
        self.env.invalidate_all()
        self.assertEqual((comprobante.estado, factura.payment_state), ('pendiente', 'not_paid'))
        mitad = round(factura.amount_total * 0.5, 2)
        self.valida_caja(comprobante, monto=mitad)
        self.assertEqual((comprobante.estado, factura.payment_state), ('validado', 'partial'))
        self.assertEqual(comprobante.monto_pagado, mitad)

    def test_gerencia_puede_registrar_un_primer_abono_menor(self):
        caso, orden, factura, mensaje = self.preparar()
        comprobante = self.a_caja(caso, mensaje, orden)
        self.valida_caja(comprobante, monto=round(factura.amount_total * 0.1, 2), usuario=self.gerencia)
        self.assertEqual((comprobante.estado, comprobante.resuelto_por), ('validado', self.gerencia))

    def test_sin_factura_publicada_dice_que_primero_hay_que_facturar(self):
        caso, orden, _f, mensaje = self.preparar(facturada=False)
        comprobante = self.a_caja(caso, mensaje, orden)
        accion = comprobante.with_user(self.caja).action_validar()
        asistente = self.env['dcasa.za.comprobante.validar'].with_user(self.caja).with_context(
            **accion['context']).create({'diario_id': self.diario.id})
        self.assertIn('todavía no tiene una factura publicada', asistente.aviso)
        with self.assertRaisesRegex(UserError, 'factura publicada'):
            asistente.action_confirmar()
        self.assertEqual(comprobante.estado, 'pendiente')

    def test_el_monto_tiene_que_estar_entre_cero_y_lo_que_falta(self):
        caso, orden, factura, mensaje = self.preparar()
        comprobante = self.a_caja(caso, mensaje, orden)
        for monto in (-5.0, factura.amount_total + 1):
            accion = comprobante.with_user(self.caja).action_validar()
            asistente = self.env['dcasa.za.comprobante.validar'].with_user(self.caja).with_context(
                **accion['context']).create({'diario_id': self.diario.id, 'monto': monto})
            with self.assertRaisesRegex(UserError, 'mayor que cero'):
                asistente.action_confirmar()

    def test_un_comprobante_ya_resuelto_no_se_vuelve_a_resolver(self):
        caso, orden, _f, mensaje = self.preparar()
        comprobante = self.a_caja(caso, mensaje, orden)
        self.valida_caja(comprobante)
        for boton in ('action_validar', 'action_rechazar'):
            with self.assertRaisesRegex(UserError, 'ya está validado'):
                getattr(comprobante.with_user(self.caja), boton)()
        with self.assertRaisesRegex(UserError, 'ya está validado'):
            self.za.za_proponer_comprobante(comprobante.id, True)


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestRechazar(ComprobanteCase):

    def rechaza(self, comprobante, motivo, usuario=None):
        usuario = usuario or self.caja
        accion = comprobante.with_user(usuario).action_rechazar()
        asistente = self.env['dcasa.za.comprobante.rechazar'].with_user(usuario).with_context(
            **accion['context']).create({'motivo': motivo})
        return asistente.action_confirmar()

    def test_caja_rechaza_con_su_motivo_y_la_persona_se_entera(self):
        enviados = self.telegram(self.persona)
        caso, orden, factura, mensaje = self.preparar()
        comprobante = self.a_caja(caso, mensaje, orden)
        self.rechaza(comprobante, '  El monto no   coincide con el pedido ')
        self.assertEqual((comprobante.estado, comprobante.motivo_rechazo, comprobante.resuelto_por),
                         ('rechazado', 'El monto no coincide con el pedido', self.caja))
        self.assertEqual(factura.payment_state, 'not_paid', 'rechazar no registra ningún pago')
        caso.invalidate_recordset()
        self.assertEqual(caso.etapa, 'cotizado', 'el caso sigue abierto')
        aviso = [texto for _chat, texto in enviados if 'rechazó el comprobante' in texto]
        self.assertEqual(len(aviso), 1)
        self.assertIn('Motivo: el monto no coincide con el pedido.', aviso[0])   # texto ⚠9

    def test_el_motivo_es_obligatorio(self):
        caso, orden, _f, mensaje = self.preparar()
        comprobante = self.a_caja(caso, mensaje, orden)
        for motivo in ('  ', 'ab'):
            with self.assertRaises(UserError, msg=repr(motivo)):
                self.rechaza(comprobante, motivo)
        self.assertEqual(comprobante.estado, 'pendiente')

    def test_un_rechazado_se_puede_volver_a_mandar_con_el_mismo_mensaje(self):
        caso, orden, _f, mensaje = self.preparar()
        comprobante = self.a_caja(caso, mensaje, orden)
        self.rechaza(comprobante, 'No se lee la foto')
        nuevo = self.a_caja(caso, mensaje, orden)
        self.assertNotEqual(nuevo, comprobante)
        self.assertEqual((comprobante.estado, nuevo.estado), ('rechazado', 'pendiente'))


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestPropuestaDelAgente(ComprobanteCase):

    def test_el_agente_propone_cuadra_o_no_cuadra_y_no_valida_nada(self):
        caso, orden, factura, mensaje = self.preparar()
        comprobante = self.a_caja(caso, mensaje, orden)
        fila = self.por_el_mcp(self.agente).za_proponer_comprobante(
            comprobante.id, True, '  El monto   y la fecha cuadran  ')['comprobante']
        self.assertEqual((fila['propuesta'], fila['propuesta_nota'], fila['propuesta_por']),
                         ('cuadra', 'El monto y la fecha cuadran', 'Agente Hark'))
        self.assertEqual((comprobante.estado, factura.payment_state), ('pendiente', 'not_paid'))
        fila = self.por_el_mcp(self.agente).za_proponer_comprobante(comprobante.id, False)['comprobante']
        self.assertEqual((fila['propuesta'], fila['propuesta_nota']), ('no_cuadra', ''))
        self.assertEqual(self.eventos(caso, 'nota').filtered(lambda e: 'Propuso' in e.detalle).mapped('canal'),
                         ['mcp', 'mcp'])

    def test_valida_lo_que_se_manda(self):
        caso, orden, _f, mensaje = self.preparar()
        comprobante = self.a_caja(caso, mensaje, orden)
        for cuadra in ('si', 1, None):
            with self.assertRaises(UserError, msg=repr(cuadra)):
                self.za.za_proponer_comprobante(comprobante.id, cuadra)
        for malo in (0, True, 'x', 99999999):
            with self.assertRaises(UserError, msg=repr(malo)):
                self.za.za_proponer_comprobante(malo, True)
        with self.assertRaises(UserError):
            self.za.za_proponer_comprobante(comprobante.id, True, nota=5)
        nota_larga = 'n' * 400
        self.assertEqual(len(self.za.za_proponer_comprobante(comprobante.id, True, nota_larga)[
            'comprobante']['propuesta_nota']), 300)

    def test_quien_puede_proponer_y_ver_la_lista(self):
        caso, orden, _f, mensaje = self.preparar()
        comprobante = self.a_caja(caso, mensaje, orden)
        for usuario in (self.vendedora, self.caja, self.interno):
            with self.assertRaises(AccessError, msg=usuario.name):
                self.Caso.with_user(usuario).za_proponer_comprobante(comprobante.id, True)
            with self.assertRaises(AccessError, msg=usuario.name):
                self.Caso.with_user(usuario).za_comprobantes()
        lista = self.Caso.with_user(self.agente).za_comprobantes()
        self.assertEqual([c['id'] for c in lista['comprobantes']], [comprobante.id])
        self.assertEqual(self.za.za_comprobantes('validado')['comprobantes'], [])
        for estado in ('nada', None, 7):
            with self.assertRaises(UserError, msg=repr(estado)):
                self.za.za_comprobantes(estado)
        for limite in (0, True, 101):
            with self.assertRaises(UserError, msg=repr(limite)):
                self.za.za_comprobantes('todos', limite)
