"""El paso «Chofer» de la franja del pedido de la Zona de Ataque (boceto de Hillary, 2026-12-19) y sus botones.

La franja (``dcasa_zona_ataque/models/franja_pedido.py``) siempre pinta Pago → Bodega → Chofer. Aquí se hereda
``_za_franja_chofer`` para decir lo que de verdad pasa con la entrega del chofer:

* sin pago: «espera el pago» (gris; la Zona nunca declara un pago: lo dice Caja o la pasarela);
* pagado y listo: «listo para salir» con **Mandar al chofer** (el mismo ``_mandar_orden`` de siempre);
* en la lista de los choferes / con un chofer («En camino · Carlos»), con el enlace de WhatsApp para avisarle y el texto
  «sale hoy» para el cliente (se pone en la caja de escribir: sale por el camino normal de la Zona, con sus frenos);
* «No estuvo en casa», «Se devolvió · nota del chofer», «Bodega lo recibió», reprogramada para otro día, entregado.

``za_franja_accion(caso_id, orden_id, accion, entrega)`` solo llama a lo que YA existe en el tablero de entregas, con
los mismos permisos (``exigir_asignador``: Gerencia y la persona de la Zona; ``exigir_recibidor`` para «Recibido en
bodega»: Gerencia y la jefatura de Inventario). Nada de esto toca pagos, facturas ni inventario:

* ``mandar`` → ``_mandar_orden`` (lo listo y pagado completo de esa venta);
* ``soltar`` → ``_soltar`` (el chofer deja de llevarla y vuelve a la lista de los choferes);
* ``reofrecer`` → ``_reofrecer`` (tras «No estuvo en casa», otro intento);
* ``mandar_de_nuevo`` → ``_mandar_entrega`` (la reprogramada cuyo día llegó);
* ``recibido_en_bodega`` → ``_recibir_en_bodega`` (lo devuelto ya está en bodega; no mueve inventario ni dinero).

Un agente de IA no usa nada de esto (es mercancía de verdad): ``_za_quien(permitir_agente=False)``.
"""
from odoo import api, models
from odoo.exceptions import UserError

from ..motor import reglas
from ..motor import tablero as motor_tablero
from .entrega import puede_asignar
from .mandar import RETIRO, SIN_CHOFER
from .reprogramar import hoy_panama, puede_recibir

ACCIONES = ('mandar', 'soltar', 'reofrecer', 'mandar_de_nuevo', 'recibido_en_bodega')
MAX_NOTA_EN_LA_FRANJA = 140


def _nombre_de_pila(nombre):
    """«Alejandro Flores» → «Alejandro» (como el aviso de WhatsApp: nada más del chofer)."""
    return (nombre or '').strip().split(' ')[0] if (nombre or '').strip() else ''


def _accion(clave, texto, entrega=None, peligro=False):
    """Un botón del paso «Chofer»: ``clave`` es la de ``za_franja_accion``; ``entrega`` la que se ve (si cambió entre
    mirar y tocar, no se toca a ciegas)."""
    return {'clave': clave, 'texto': texto, 'entrega': entrega.name if entrega else '', 'peligro': peligro}


class ZaCasoFranjaChofer(models.Model):
    _inherit = 'dcasa.za.caso'

    @api.private
    def _za_entrega_de_la_franja(self, orden):
        """La entrega del chofer que la franja sigue: la más reciente de la venta (vacía si no hay)."""
        return self.env['dcasa.chofer.entrega'].sudo().search([('order_id', '=', orden.id)], order='id desc',
                                                                 limit=1)

    @api.private
    def _za_franja_chofer(self, orden, pagado, bodega):
        paso = super()._za_franja_chofer(orden, pagado, bodega)
        if bodega.get('estado') == 'salio' and self.env['dcasa.chofer.ajustes']._listo_en_bodega_vigente()[0]:
            # «Listo en bodega» (decisión del dueño, 19 dic 2026): validar la salida no es «salió»; el paso de Bodega
            # de la franja (que arma la Zona) lo dice con la palabra nueva.
            bodega['texto'] = self.env._('Listo en bodega')
        if not pagado:
            return paso
        Entrega = self.env['dcasa.chofer.entrega']
        # Los botones según quien MIRA (la franja corre con sudo: el permiso se pregunta sin él).
        quien_mira = self.env(su=False)
        entrega = self._za_entrega_de_la_franja(orden)
        choferes = Entrega._choferes_que_cuentan()
        if not entrega:
            return self._za_franja_sin_entrega(paso, orden, bodega, choferes, puede_asignar(quien_mira))
        avisos = [{'chofer': _nombre_de_pila(a['chofer']), 'enlace': a['enlace']}
                  for a in Entrega._avisos_whatsapp(entrega, choferes)]
        base = dict(paso, entrega=entrega.name, chofer=entrega.chofer_id.name or '', avisos=avisos)
        if entrega.estado in ('tomada', 'disponible', 'entregada', 'cancelada'):
            return self._za_franja_en_ruta(base, orden, entrega, puede_asignar(quien_mira))
        return self._za_franja_volvio(base, orden, entrega, choferes, quien_mira)

    @api.private
    def _za_franja_sin_entrega(self, paso, orden, bodega, choferes, asigna):
        """Pagado y sin entrega del chofer todavía: listo para mandar, retiro en tienda, o lo que falta."""
        revision = self.env['dcasa.chofer.entrega']._revisar_orden(orden)
        if revision['a_domicilio'] is False:
            return dict(paso, estado='retiro', texto=self.env._('Retira en la tienda'), detalle='')
        if revision['mandables'] and choferes:
            acciones = [_accion('mandar', self.env._('Mandar al chofer'))] if asigna else []
            return dict(paso, estado='lista', detalle=self.env._('listo para salir'), acciones=acciones)
        if bodega.get('estado') == 'salio' and not revision['mandables']:
            return dict(paso, estado='salio', texto=self.env._('Salió sin chofer'),
                        detalle=self.env._('Bodega lo despachó'))
        faltas = [f for f in revision['faltas'] if f != RETIRO]
        if revision['mandables'] and not choferes:
            faltas.append(SIN_CHOFER)
        return dict(paso, estado='falta', detalle=self.env._('todavía no se puede mandar'), faltas=faltas[:3])

    @api.private
    def _za_franja_en_ruta(self, base, orden, entrega, asigna):
        """Con los choferes: en la lista, con un chofer (en camino), entregado o despachado sin chofer."""
        nombre = _nombre_de_pila(entrega.chofer_id.name)
        if entrega.estado == 'tomada':
            acciones = [_accion('soltar', self.env._('Quitárselo a %s', nombre), entrega, peligro=True)] \
                if asigna else []
            # El aviso «sale hoy» de siempre (``dcasa_ubicacion``), para ponerlo en la caja: sale por la Zona, con sus
            # frenos (no por el asistente).
            texto_sale_hoy = orden.sudo()._dcasa_texto_sale_hoy()
            texto = self.env._('En camino · %s', nombre) if entrega.en_camino_el \
                else self.env._('Con el chofer · %s', nombre)
            return dict(base, estado='en_camino', texto=texto,
                        detalle=self.env._('avisar al cliente «sale hoy»'), texto_sale_hoy=texto_sale_hoy,
                        acciones=acciones)
        if entrega.estado == 'disponible':
            return dict(base, estado='ofrecida', texto=self.env._('En la lista de los choferes'),
                        detalle=self.env._('nadie lo ha tomado todavía'))
        if entrega.estado == 'entregada':
            nota = (entrega.ultima_nota or '').strip()[:MAX_NOTA_EN_LA_FRANJA]
            if entrega.entregada_a_mano_por_id:
                texto = self.env._('Entregado · marcado a mano por %s',
                                   _nombre_de_pila(entrega.entregada_a_mano_por_id.name))
            else:
                texto = self.env._('Entregado · %s', nombre) if nombre else self.env._('Entregado')
            return dict(base, estado='entregada', texto=texto, detalle=nota, avisos=[])
        return dict(base, estado='salio', texto=self.env._('Salió sin chofer'),
                    detalle=self.env._('Bodega lo despachó'), avisos=[])

    @api.private
    def _za_franja_volvio(self, base, orden, entrega, choferes, quien_mira):
        """Lo que no se entregó: «No estuvo en casa», «Se devolvió» (y si Bodega ya lo recibió) o lo que espera
        (reprogramado, o la salida todavía no está lista). Los botones son los del tablero, con sus permisos."""
        asigna = puede_asignar(quien_mira)
        nota = (entrega.ultima_nota or '').strip()[:MAX_NOTA_EN_LA_FRANJA]
        if entrega.estado == 'no_estuvo':
            acciones = [_accion('reofrecer', self.env._('Volver a ofrecer'), entrega)] if asigna else []
            return dict(base, estado='no_estuvo', texto=self.env._('No estuvo en casa'), detalle=nota,
                        acciones=acciones, ayuda=self.env._('Para acordar otro día: Envíos › Tablero de entregas › '
                                                            'Reprogramar.'))
        if entrega.estado == 'devuelta':
            if entrega.recibida_en_bodega_el:
                return dict(base, estado='recibida', texto=self.env._('Bodega lo recibió'),
                            detalle=entrega.recibida_por_id.name or '',
                            ayuda=self.env._('Volvió a bodega. Volver a mandarlo se arregla a mano en Envíos: lo '
                                             'devuelto no mueve inventario solo.'))
            acciones = [_accion('recibido_en_bodega', self.env._('Recibido en bodega'), entrega)] \
                if puede_recibir(quien_mira) else []
            return dict(base, estado='devuelta', texto=self.env._('Se devolvió'), detalle=nota, acciones=acciones,
                        ayuda='' if acciones else self.env._('Bodega o Gerencia marca «Recibido en bodega» cuando '
                                                             'llegue.'))
        if entrega.reprogramada_para:
            llego = entrega.reprogramada_para <= hoy_panama(self.env)
            acciones = [_accion('mandar_de_nuevo', self.env._('Mandar de nuevo'), entrega)] if asigna and llego else []
            return dict(base, estado='reprogramada', texto=self.env._('Reprogramada'),
                        detalle=motor_tablero.para_txt(entrega.reprogramada_para, entrega.reprogramada_franja or ''),
                        acciones=acciones)
        revision = self.env['dcasa.chofer.entrega']._revisar_orden(orden)
        if revision['mandables'] and choferes and asigna:
            return dict(base, estado='lista', detalle=self.env._('listo para salir'),
                        acciones=[_accion('mandar', self.env._('Mandar al chofer'), entrega)])
        return dict(base, estado='falta', detalle=self.env._('todavía no se puede mandar'),
                    faltas=[f for f in revision['faltas'] if f != RETIRO][:3])

    @api.model
    def za_franja_accion(self, caso_id, orden_id, accion, entrega=None):
        """Un botón del paso «Chofer» de la franja. Solo lo que ya existe en el tablero de entregas, con sus mismos
        permisos; devuelve ``{mensaje, avisos, franja}``. Nunca toca pagos, facturas ni inventario."""
        usuario = self._za_quien(permitir_agente=False, escribe=True)
        caso = self._za_caso_para(caso_id, abierto=False)
        if accion not in ACCIONES:
            raise UserError(self.env._('Ese botón no existe.'))
        if isinstance(orden_id, bool) or not isinstance(orden_id, int):
            raise UserError(self.env._('Esa venta no existe.'))
        orden = caso._za_ordenes_para_el_chofer().filtered(lambda o: o.id == orden_id)
        if not orden:
            raise UserError(self.env._('Esa venta no es de este cliente o ya no está confirmada.'))
        Entrega = self.env['dcasa.chofer.entrega'].with_user(usuario)
        avisos = []
        if accion == 'mandar':
            resultado = Entrega._mandar_orden(orden, usuario)
            mensaje, avisos = resultado['mensaje'], resultado.get('avisos') or []
        else:
            fila = caso._za_entrega_de_la_franja(orden)
            if not fila or (entrega is not None and fila.name != entrega):
                raise UserError(self.env._('Esa entrega cambió: vuelve a mirar la franja.'))
            fila = fila.with_user(usuario)
            if accion == 'soltar':
                if fila.sudo().estado != 'tomada':
                    raise UserError(self.env._('Esa entrega ya no la lleva un chofer.'))
                quien = fila.sudo().chofer_id.name or ''
                fila._soltar(self.env._('Se lo quitó %s desde la Zona de Ataque.', usuario.name), usuario=usuario)
                mensaje = self.env._('Listo: %s ya no lo lleva. Volvió a la lista de los choferes.', quien)
                avisos = Entrega._avisos_whatsapp(fila)
            elif accion == 'reofrecer':
                if fila.sudo().estado != 'no_estuvo':
                    raise UserError(self.env._('Solo se vuelve a ofrecer una entrega en «No estuvo en casa».'))
                fila._reofrecer(self.env._('La volvió a ofrecer %s desde la Zona de Ataque.', usuario.name))
                mensaje = self.env._('Listo: está otra vez en la lista de los choferes.')
                avisos = Entrega._avisos_whatsapp(fila)
            elif accion == 'mandar_de_nuevo':
                resultado = fila._mandar_entrega(usuario)
                mensaje, avisos = resultado['mensaje'], resultado.get('avisos') or []
            else:
                fila._recibir_en_bodega(usuario=usuario)
                mensaje = self.env._('Listo: Bodega ya tiene lo devuelto. No se movió inventario ni dinero.')
        avisos = [{'chofer': _nombre_de_pila(a['chofer']), 'enlace': a['enlace']} for a in avisos]
        return {'mensaje': mensaje, 'avisos': avisos, 'franja': self.za_franja_pedido(caso.id, orden.id),
                'estado': reglas.NOMBRES.get(caso._za_entrega_de_la_franja(orden).estado, '')}
